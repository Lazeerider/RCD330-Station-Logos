/*
 * librcdlogo — logos de stations FM sur les présélections du RCD330 (logiciel 5614).
 *
 * Chargée par LD_PRELOAD dans le HMI d'origine (/opt/rcdlogo/hmi) par le lanceur
 * /opt/hmi. Rien n'est modifié sur la mémoire flash du HMI : les changements sont
 * faits en mémoire, dans le processus, à chaque démarrage.
 *
 * Principe
 *  1. À l'initialisation, vérifie que le binaire est exactement celui de la version
 *     5614 analysée (taille, vtable, chaînes, 45 enregistrements d'image, octets de
 *     code). Au moindre écart, la bibliothèque ne fait rien.
 *  2. Remplace les entrées 62 et 63 de la vtable de VTunerPresetsBar : ce sont les deux
 *     variantes de SetText(tuile, ...) qu'appelle VTunerMainPage::UpdatePresetsInfo pour
 *     écrire la fréquence de chaque tuile (« 104.3 » suivi du glyphe U+F848 « MHz ») ou
 *     la vider. Les relais notent la fréquence puis appellent la fonction d'origine.
 *  3. Chaque tuile a ses propres enregistrements d'image pour le fond normal, appuyé et
 *     actif (mais tous pointent vers les mêmes fichiers). On fait pointer ceux de la tuile
 *     vers le fichier « fond + logo » de sa fréquence, ou on les remet à l'origine.
 *     Le cache de textures du HMI est indexé par l'adresse de la chaîne du chemin : une
 *     nouvelle chaîne force le chargement du nouveau fichier (fopen + RLE, cf. rapport).
 *  4. Un fil de fond importe les logos préparés par l'outil PC depuis une clé USB ou une
 *     carte SD (dossier RCDLOGO), ou depuis /opt/rcdlogo/import (paquet de mise à jour),
 *     et confirme au lanceur, après 30 s, que le démarrage s'est bien passé.
 *  5. Deux modes, choisis par le jeu de logos (ligne « mode » de manifest.txt) :
 *     - frequence (par défaut) : le logo est celui de la fréquence de la tuile ;
 *     - station : le logo est celui du nom RDS reçu sur cette fréquence, avec la fréquence
 *       en secours (règles dans stations.h). Une entrée de la vtable de VAMFMProxy est alors
 *       remplacée aussi, pour lire les noms dans les messages du tuner. En mode frequence,
 *       elle n'est pas touchée.
 *
 * Compilation : voir build.sh (zig cc, ARMv5TE soft-float, glibc 2.13, -z lazy).
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <mntent.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#include "hmi5614.h"
#include "stations.h"

#define RCDLOGO_VERSION "2.0"

/* ------------------------------------------------------------------ chemins */

static char g_state[128] = "/pss2/rcdlogo";      /* état persistant (UBIFS, 8 Mo) */
static char g_opt[128] = "/opt/rcdlogo";         /* fichiers installés (lecture seule) */

#define FM_DIR "fm"                              /* jeu de logos courant */
#define FM_NEW "fm.nouveau"
#define FM_OLD "fm.precedent"
#define FM_TMP "fm.echange"
#define LEARNED "stations.txt"                   /* mode station : ce qui a été appris */

/* ------------------------------------------------------------------ limites */

#define N_TILES 15
#define N_STATES 3      /* 0 = normal (n), 1 = appuyé (p), 2 = actif (a) */
#define MAX_SET_BYTES (2u << 20)        /* taille maximale d'un jeu : 2 Mo */
#define MIN_FREE_AFTER (2u << 20)       /* espace libre à laisser sur /pss2 : 2 Mo */
#define CONFIRM_SECONDS 30              /* démarrage confirmé au lanceur après 30 s */
#define CRASH_WINDOW_S 20               /* plantage attribué à un logo posé depuis moins de 20 s */
#define POLL_SECONDS 2                  /* scrutation des clés USB / cartes SD */
#define LEARNED_SAVE_S 60               /* au plus une écriture de ce qui est appris par minute */
#define LEARNED_MAX 16384
#define JOURNAL_MAX 32768

static const char STATE_CHAR[N_STATES] = {'n', 'p', 'a'};

/* ------------------------------------------------------- structures du HMI */

struct img_rec {            /* enregistrement d'image du HMI (24 octets, .rodata) */
    uint8_t format;         /* 0x41 = RGBA8888 */
    uint8_t flags;          /* bits 0-6 : 2 = RLE */
    uint16_t unk2;
    uint32_t unk4;
    uint32_t size;          /* taille du fichier : budget de lecture du décodeur RLE */
    uint16_t w, h;
    uint32_t color;
    const char *path;       /* chemin du fichier, clé du cache de textures */
};
_Static_assert(sizeof(struct img_rec) == 24, "img_rec");

static struct img_rec *rec_of(unsigned id)
{
    return (struct img_rec *)(HMI_IMG_TABLE + 24u * id);
}

typedef int (*settext_fn)(void *self, int idx, const void *arg, int extra);
typedef int (*recvmsg_fn)(void *self, int group, int event, const uint8_t *data, int len);

/* Barrière mémoire fournie par le noyau ARM (« kuser helper » __kuser_memory_barrier).
 * En ARMv5, __sync_synchronize() deviendrait un appel à une fonction absente du firmware ;
 * le HMI utilise lui-même l'aide voisine 0xffff0fc0 (__kuser_cmpxchg). */
typedef void (*kuser_barrier_fn)(void);
#define memory_barrier() ((kuser_barrier_fn)0xffff0fa0u)()

/* ------------------------------------------------------------------- état */

enum mode { MODE_FREQUENCE, MODE_STATION };
static const char *const MODE_NAME[] = {"frequence", "station"};

struct entry {                          /* une station de manifest.txt ou d'index.txt */
    char id[ST_ID];                     /* « 10430 » (fréquence) ou « s07 » : nom des fichiers */
    char label[ST_LABEL];
    char words[ST_LABEL];
    char rds[ST_MAX_RDS][ST_PS + 2];
    int nrds;
    uint32_t size[N_STATES];            /* index.txt seulement */
};

struct list {
    enum mode mode;
    int n;
    struct entry e[ST_MAX_LOGOS];
};

struct logo_set {                       /* un jeu de logos chargé en mémoire */
    char dir[160];
    enum mode mode;
    uint32_t size[ST_MAX_LOGOS][N_STATES];
    char *path[ST_MAX_LOGOS][N_STATES]; /* chaînes créées à la demande, jamais libérées */
    struct stations st;                 /* stations de la liste ; noms RDS en mode station */
};

struct probe_set {                      /* images numérotées du mode sonde */
    uint32_t size[N_TILES][N_STATES];
    char *path[N_TILES][N_STATES];
    int count;
};

static pthread_mutex_t g_mx = PTHREAD_MUTEX_INITIALIZER;
static int g_ready;                     /* identité vérifiée et vtable modifiée */
static int g_active = 1;                /* 0 après « désactiver » */
static int g_selftest;                  /* autotest sous qemu : pas d'appel d'origine */
static struct logo_set *g_set;          /* jeu courant (NULL = aucun) */
static struct probe_set *g_probe;       /* mode sonde si non NULL */
static int g_tile_freq[N_TILES];        /* fréquence affichée par tuile (10 kHz), 0 = aucune */
static int g_tile_logo[N_TILES];        /* logo posé sur la tuile (rang dans le jeu), -1 = aucun */
static settext_fn g_orig_str, g_orig_id;
static recvmsg_fn g_orig_msg;
static volatile pid_t g_lib_tid;        /* fil en train d'exécuter un relais de SetText */
static volatile pid_t g_msg_tid;        /* idem pour le relais des messages du tuner */
static volatile pid_t g_bg_tid;         /* fil de fond de la bibliothèque */
static unsigned g_hook_calls;
static unsigned g_msg_calls;            /* messages du tuner lus (mode station) */
static long g_saved_s = -LEARNED_SAVE_S; /* dernière écriture de stations.txt */
static long g_clock_shift;              /* autotest : avance de l'horloge */
static volatile long g_last_logo_s = -1; /* dernière pose d'un de nos logos (horloge monotone) */

/* ---------------------------------------------------------------- journal */

static void journal(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static void journal(const char *fmt, ...)
{
    char path[200], line[512];
    struct stat st;
    va_list ap;
    int n, fd;
    time_t t = time(NULL);
    struct tm tmv;

    localtime_r(&t, &tmv);
    n = (int)strftime(line, 32, "%Y-%m-%d %H:%M:%S ", &tmv);
    va_start(ap, fmt);
    n += vsnprintf(line + n, sizeof(line) - (size_t)n - 2, fmt, ap);
    va_end(ap);
    if (n > (int)sizeof(line) - 2)
        n = (int)sizeof(line) - 2;
    line[n++] = '\n';
    if (g_selftest)
        (void)!write(2, line, (size_t)n);
    snprintf(path, sizeof(path), "%s/journal.txt", g_state);
    if (stat(path, &st) == 0 && st.st_size > JOURNAL_MAX) {
        char old[208];
        snprintf(old, sizeof(old), "%s/journal.1", g_state);
        rename(path, old);
    }
    fd = open(path, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        (void)!write(fd, line, (size_t)n);
        close(fd);
    }
}

/* -------------------------------------------------------- outils fichiers */

static int path_join(char *out, size_t n, const char *a, const char *b)
{
    int r = snprintf(out, n, "%s/%s", a, b);
    return (r < 0 || (size_t)r >= n) ? -1 : 0;
}

static int file_exists(const char *path)
{
    struct stat st;
    return stat(path, &st) == 0;
}

static int write_all(int fd, const void *buf, size_t n)
{
    const uint8_t *p = buf;
    while (n) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        p += w;
        n -= (size_t)w;
    }
    return 0;
}

/* Écrit un fichier en entier puis le synchronise (UBIFS, coupure d'alimentation). */
static int write_file(const char *path, const void *buf, size_t n)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return -1;
    if (write_all(fd, buf, n) < 0 || fsync(fd) < 0) {
        close(fd);
        unlink(path);
        return -1;
    }
    return close(fd);
}

static int write_text(const char *path, const char *text)
{
    return write_file(path, text, strlen(text));
}

/* Lit un fichier entier (au plus maxlen octets). Renvoie un tampon à libérer. */
static uint8_t *read_file(const char *path, size_t maxlen, size_t *len)
{
    struct stat st;
    uint8_t *buf;
    size_t got = 0;
    int fd = open(path, O_RDONLY);

    if (fd < 0)
        return NULL;
    if (fstat(fd, &st) < 0 || st.st_size < 0 || (size_t)st.st_size > maxlen) {
        close(fd);
        return NULL;
    }
    buf = malloc((size_t)st.st_size + 1);
    if (!buf) {
        close(fd);
        return NULL;
    }
    while (got < (size_t)st.st_size) {
        ssize_t r = read(fd, buf + got, (size_t)st.st_size - got);
        if (r < 0 && errno == EINTR)
            continue;
        if (r <= 0)
            break;
        got += (size_t)r;
    }
    close(fd);
    if (got != (size_t)st.st_size) {
        free(buf);
        return NULL;
    }
    buf[got] = 0;
    *len = got;
    return buf;
}

/* Supprime un dossier qui ne contient que des fichiers (nos dossiers fm*). */
static void remove_dir(const char *dir)
{
    char p[300];
    struct dirent *e;
    DIR *d = opendir(dir);

    if (!d)
        return;
    while ((e = readdir(d)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, ".."))
            continue;
        if (path_join(p, sizeof(p), dir, e->d_name) == 0)
            unlink(p);
    }
    closedir(d);
    rmdir(dir);
}

static void sync_dir(const char *dir)
{
    int fd = open(dir, O_RDONLY);
    if (fd >= 0) {
        fsync(fd);
        close(fd);
    }
}

/* Cherche un nom dans un dossier sans tenir compte de la casse (clés FAT). */
static int ci_find(const char *dir, const char *name, char *out, size_t n)
{
    struct dirent *e;
    DIR *d;
    int found = -1;

    if (path_join(out, n, dir, name) == 0 && file_exists(out))
        return 0;
    d = opendir(dir);
    if (!d)
        return -1;
    while ((e = readdir(d)) != NULL) {
        if (!strcasecmp(e->d_name, name)) {
            found = path_join(out, n, dir, e->d_name);
            break;
        }
    }
    closedir(d);
    return found;
}

static void state_path(char *out, size_t n, const char *name)
{
    snprintf(out, n, "%s/%s", g_state, name);
}

/* ------------------------------------------------------------ format RLE */

/* Vérifie qu'un tampon est un flux RLE complet de w*h pixels RGBA, sans octet en trop.
 * Octet de commande : bit 7 = répétition du pixel suivant (n+1) fois, sinon (n+1)
 * pixels littéraux ; n = bits 0-6. Même format que les *_ovg.bin du firmware. */
static int rle_check(const uint8_t *b, size_t n, unsigned w, unsigned h)
{
    size_t i = 0, px = 0, need = (size_t)w * h;

    while (i < n && px < need) {
        unsigned c = b[i++], cnt = (c & 0x7fu) + 1u;
        size_t len = (c & 0x80u) ? 4u : 4u * cnt;
        if (len > n - i)
            return -1;
        i += len;
        px += cnt;
    }
    return (px == need && i == n) ? 0 : -1;
}

static size_t rle_max_size(int state)
{
    size_t px = (size_t)hmi_state_w[state] * hmi_state_h[state];
    return px * 4 + (px + 127) / 128;
}

/* ---------------------------------------------------- texte de la tuile */

/* Fréquence FM (unités de 10 kHz) d'un texte UTF-16 « 104.3 » + U+F848, sinon 0. */
static int parse_fm_utf16(const uint16_t *s, int n)
{
    int i = 0, v = 0, nd = 0, dec = -1, mhz = 0;

    while (i < n && s[i] == ' ')
        i++;
    for (; i < n; i++) {
        uint16_t c = s[i];
        if (c >= '0' && c <= '9') {
            if (++nd > 6)
                return 0;
            v = v * 10 + (c - '0');
            if (dec >= 0)
                dec++;
        } else if ((c == '.' || c == ',') && dec < 0) {
            dec = 0;
        } else {
            break;
        }
    }
    if (nd == 0 || dec < 1 || dec > 2)
        return 0;
    for (; i < n; i++)
        if (s[i] == 0xF848 || s[i] == 'M' || s[i] == 'm')
            mhz = 1;
    if (!mhz)
        return 0;
    if (dec == 1)
        v *= 10;
    return st_slot(v) < 0 ? 0 : v;
}

/* QString de Qt 4.7 : un pointeur d -> {ref, alloc, size, data, bits, array[]}. */
static int qstring_fm(const void *qs)
{
    const uint8_t *d;
    const uint16_t *data;
    int size;

    if (!qs || ((uintptr_t)qs & 3u))
        return 0;
    d = *(const uint8_t *const *)qs;
    if (!d || ((uintptr_t)d & 3u) || (uintptr_t)d < 0x8000u)
        return 0;
    size = *(const int *)(d + 8);
    data = *(const uint16_t *const *)(d + 12);
    if (data != (const uint16_t *)(d + 18) || size <= 0 || size > 24)
        return 0;
    return parse_fm_utf16(data, size);
}


/* ----------------------------------------------------------- jeux de logos */

/* Fréquence d'un identifiant de station : « 10430 » -> 10430, « s07 » -> 0 (station sans
 * fréquence, reconnue seulement par son nom), -1 s'il est invalide. L'identifiant est le
 * début du nom des fichiers : chiffres et minuscules seulement. */
static int id_freq(const char *id)
{
    size_t n = strlen(id);

    if (n && strspn(id, "0123456789") == n)
        return st_slot(atoi(id)) < 0 ? -1 : atoi(id);
    return n > 1 && id[0] == 's' && strspn(id + 1, "0123456789") == n - 1 ? 0 : -1;
}

/* Lignes communes à manifest.txt (« clé=valeur ») et à index.txt (« clé valeur ») :
 *   mode station
 *   logo 10430 RMC          identifiant et nom affiché
 *   mots 10430 RMC          mots du nom, sans accents, en majuscules
 *   rds 10430 RMC           nom RDS, une ligne par nom ; « ICI* » : commence par ICI
 * Renvoie 0 si la clé n'est pas l'une d'elles. */
static int list_line(struct list *l, const char *key, const char *val)
{
    char id[ST_ID];
    size_t n = strcspn(val, " ");
    struct entry *e = NULL;

    if (!strcmp(key, "mode")) {
        l->mode = !strcmp(val, MODE_NAME[MODE_STATION]) ? MODE_STATION : MODE_FREQUENCE;
        return 1;
    }
    if (strcmp(key, "logo") && strcmp(key, "mots") && strcmp(key, "rds"))
        return 0;
    if (n >= sizeof(id))
        return 1;
    memcpy(id, val, n);
    id[n] = 0;
    val += n;
    while (*val == ' ')
        val++;
    for (int i = 0; i < l->n; i++)
        if (!strcmp(l->e[i].id, id))
            e = &l->e[i];
    if (key[0] == 'l') {
        if (e || l->n == ST_MAX_LOGOS || id_freq(id) < 0)
            return 1; /* doublon, liste pleine ou identifiant invalide : ligne ignorée */
        e = &l->e[l->n++];
        memset(e, 0, sizeof(*e));
        snprintf(e->id, sizeof(e->id), "%s", id);
        snprintf(e->label, sizeof(e->label), "%s", val);
    } else if (e && key[0] == 'm') {
        snprintf(e->words, sizeof(e->words), "%s", val);
    } else if (e && e->nrds < ST_MAX_RDS) {
        snprintf(e->rds[e->nrds++], sizeof(e->rds[0]), "%s", val);
    }
    return 1;
}

/* Charge l'index d'un dossier : les lignes de list_line, puis « 10430 n 8409 » (station,
 * état, taille) pour chaque image. L'index de la version 1 n'a que ces dernières. Un logo
 * n'est retenu que si ses trois images existent avec la taille indiquée. Pas de décodage
 * ici : les fichiers ont été vérifiés à l'import. */
static struct logo_set *set_load(const char *dir)
{
    char p[220], *line, *save = NULL;
    size_t len;
    uint8_t *txt;
    struct logo_set *s;
    struct list *l;

    if (path_join(p, sizeof(p), dir, "index.txt") < 0)
        return NULL;
    txt = read_file(p, 65536, &len);
    if (!txt)
        return NULL;
    s = calloc(1, sizeof(*s));
    l = calloc(1, sizeof(*l));
    if (!s || !l) {
        free(s);
        free(l);
        free(txt);
        return NULL;
    }
    for (line = strtok_r((char *)txt, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        unsigned size;
        char st, fn[32], *val = strchr(line, ' ');
        struct stat sb;
        int si, i;
        if (line[0] == '#' || !val)
            continue;
        *val++ = 0;
        if (list_line(l, line, val) || sscanf(val, "%c %u", &st, &size) != 2 || strlen(line) >= ST_ID)
            continue;
        si = st == 'n' ? 0 : st == 'p' ? 1 : st == 'a' ? 2 : -1;
        if (si < 0 || size == 0 || size > rle_max_size(si) || id_freq(line) < 0)
            continue;
        for (i = 0; i < l->n && strcmp(l->e[i].id, line); i++)
            ;
        if (i == l->n) { /* index de la version 1 */
            if (l->n == ST_MAX_LOGOS)
                continue;
            snprintf(l->e[l->n++].id, sizeof(l->e[0].id), "%s", line);
        }
        snprintf(fn, sizeof(fn), "%s_%c.bin", line, st);
        if (path_join(p, sizeof(p), dir, fn) == 0 && stat(p, &sb) == 0 && (uint32_t)sb.st_size == size)
            l->e[i].size[si] = size;
    }
    free(txt);
    snprintf(s->dir, sizeof(s->dir), "%s", dir);
    s->mode = l->mode;
    st_init(&s->st);
    for (int i = 0; i < l->n; i++) {
        const struct entry *e = &l->e[i];
        int k;
        if (!e->size[0] || !e->size[1] || !e->size[2])
            continue;
        k = st_add(&s->st, e->id, id_freq(e->id), e->label, e->words);
        for (int j = 0; j < e->nrds; j++)
            st_add_rds(&s->st, k, e->rds[j]);
        memcpy(s->size[k], e->size, sizeof(e->size));
    }
    free(l);
    return s;
}

static const char *set_path(struct logo_set *s, int i, int st)
{
    if (!s->path[i][st]) {
        char buf[220];
        snprintf(buf, sizeof(buf), "%s/%s_%c.bin", s->dir, s->st.logo[i].id, STATE_CHAR[st]);
        s->path[i][st] = strdup(buf);
    }
    return s->path[i][st];
}

/* Mode sonde : /opt/rcdlogo/sonde/index.txt, lignes « tuile(1-15) état taille ». */
static struct probe_set *probe_load(void)
{
    char dir[160], p[220], *line, *save = NULL;
    size_t len;
    uint8_t *txt;
    struct probe_set *s;

    snprintf(dir, sizeof(dir), "%s/sonde", g_opt);
    if (path_join(p, sizeof(p), dir, "index.txt") < 0)
        return NULL;
    txt = read_file(p, 16384, &len);
    if (!txt)
        return NULL;
    s = calloc(1, sizeof(*s));
    if (!s) {
        free(txt);
        return NULL;
    }
    for (line = strtok_r((char *)txt, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        unsigned t, size;
        char st, fn[32];
        struct stat sb;
        int si;
        if (line[0] == '#' || sscanf(line, "%u %c %u", &t, &st, &size) != 3)
            continue;
        si = st == 'n' ? 0 : st == 'p' ? 1 : st == 'a' ? 2 : -1;
        if (t < 1 || t > N_TILES || si < 0 || !size)
            continue;
        snprintf(fn, sizeof(fn), "T%02u_%c.bin", t, st);
        if (path_join(p, sizeof(p), dir, fn) < 0 || stat(p, &sb) < 0 || (uint32_t)sb.st_size != size)
            continue;
        s->size[t - 1][si] = size;
        s->path[t - 1][si] = strdup(p);
        s->count++;
    }
    free(txt);
    if (!s->count) {
        free(s);
        return NULL;
    }
    return s;
}

/* ----------------------------------------------------- tuiles du HMI */

/* Change le fichier d'un enregistrement d'image. L'ordre des écritures garde un état
 * cohérent si le rendu lit l'enregistrement en même temps : le budget (taille) est
 * d'abord porté au maximum des deux fichiers, puis le chemin change, puis le budget
 * prend sa valeur exacte. Un budget plus grand que le fichier est sans effet : le
 * décodeur s'arrête quand l'image est remplie. */
static void rec_set(struct img_rec *r, const char *path, uint32_t size)
{
    uint32_t big;

    if (r->path == path && r->size == size)
        return;
    big = r->size > size ? r->size : size;
    r->size = big;
    memory_barrier();
    r->path = path;
    memory_barrier();
    r->size = size;
    memory_barrier();
}

/* Secondes d'horloge monotone, -1 si indisponible. Appel système direct : en glibc 2.13,
 * clock_gettime est dans librt, que la bibliothèque ne charge pas. Utilisable dans un
 * gestionnaire de signal. */
static long mono_s(void)
{
    struct timespec ts;
    if (syscall(SYS_clock_gettime, CLOCK_MONOTONIC, &ts) != 0)
        return -1;
    return (long)ts.tv_sec;
}

/* Horloge des noms RDS. */
static long now_s(void)
{
    return mono_s() + g_clock_shift;
}

/* Logo de la tuile dans le jeu courant, -1 = aucun (g_mx verrouillé). */
static int tile_logo(int t)
{
    return g_active && !g_probe && g_set && g_tile_freq[t] ? st_logo_of(&g_set->st, g_tile_freq[t]) : -1;
}

/* Applique l'état d'une tuile (g_mx verrouillé). */
static void apply_tile(int t)
{
    int k = tile_logo(t);

    g_tile_logo[t] = k;
    for (int st = 0; st < N_STATES; st++) {
        const char *path = NULL;
        uint32_t size = 0;
        if (g_active && g_probe && g_probe->size[t][st]) {
            path = g_probe->path[t][st];
            size = g_probe->size[t][st];
        } else if (k >= 0) {
            path = set_path(g_set, k, st);
            size = g_set->size[k][st];
        }
        if (path)
            g_last_logo_s = mono_s(); /* le HMI va charger ce fichier au prochain dessin */
        else {
            path = (const char *)hmi_path_addr[st];
            size = hmi_state_size[st];
        }
        rec_set(rec_of(hmi_tile_rec[t][st]), path, size);
    }
}

/* Après un nom RDS : ne touche qu'aux tuiles dont le logo change (g_mx verrouillé). */
static void apply_changed(void)
{
    for (int t = 0; t < N_TILES; t++)
        if (tile_logo(t) != g_tile_logo[t])
            apply_tile(t);
}

static void refresh_all(void)
{
    pthread_mutex_lock(&g_mx);
    for (int t = 0; t < N_TILES; t++)
        apply_tile(t);
    pthread_mutex_unlock(&g_mx);
}

static void tile_update(int t, int freq)
{
    pthread_mutex_lock(&g_mx);
    g_tile_freq[t] = freq;
    apply_tile(t);
    pthread_mutex_unlock(&g_mx);
}

static pid_t my_tid(void)
{
    return (pid_t)syscall(SYS_gettid);
}

/* Relais de l'entrée 62 : SetText(tuile, const QString &texte, int). */
static int hook_settext_str(void *self, int idx, const void *qs, int extra)
{
    if (idx >= 0 && idx < N_TILES) {
        g_lib_tid = my_tid();
        tile_update(idx, qstring_fm(qs));
        g_hook_calls++;
        g_lib_tid = 0;
    }
    if (g_selftest)
        return 0;
    return g_orig_str(self, idx, qs, extra);
}

/* Relais de l'entrée 63 : SetText(tuile, int idTexte), utilisée pour une tuile vide. */
static int hook_settext_id(void *self, int idx, const void *text_id, int extra)
{
    if (idx >= 0 && idx < N_TILES) {
        g_lib_tid = my_tid();
        tile_update(idx, 0);
        g_hook_calls++;
        g_lib_tid = 0;
    }
    if (g_selftest)
        return 0;
    return g_orig_id(self, idx, text_id, extra);
}

/* ------------------------------------------- mode station : noms RDS */

/* Messages du tuner (groupe 0x6f, événement 0) qui portent un nom RDS. Les champs ne sont
 * pas alignés : lecture octet par octet.
 *   0x3d, station écoutée : fréquence (u16, 10 kHz) en +1, nom en +3, bande en +11
 *         (0 à 2 = FM) ; le microcontrôleur vide le nom quand la fréquence change ;
 *   0x40, liste FM : [1] = 1, puis des fiches de 12 octets à partir de +2 (fréquence, touche,
 *         nom en +3) ; la première est un en-tête. */
#define VMF_GROUP_TUNER 0x6f
#define MSG_CURRENT 0x3d
#define MSG_CURRENT_LEN 15
#define MSG_LIST 0x40
#define MSG_LIST_FM 1
#define MSG_LIST_ENTRY 12

static int u16le(const uint8_t *p)
{
    return p[0] | p[1] << 8;
}

static void read_names(const uint8_t *d, int len)
{
    int changed = 0;

    pthread_mutex_lock(&g_mx);
    if (g_set && g_set->mode == MODE_STATION) {
        struct stations *s = &g_set->st;
        if (d[0] == MSG_CURRENT && len >= MSG_CURRENT_LEN) {
            changed = st_current(s, d[11] <= 2 ? u16le(d + 1) : 0, d + 3, now_s());
            g_msg_calls++;
        } else if (d[0] == MSG_LIST && len > 2 && d[1] == MSG_LIST_FM) {
            for (int o = 2 + MSG_LIST_ENTRY; o + MSG_LIST_ENTRY <= len; o += MSG_LIST_ENTRY)
                changed |= st_listed(s, u16le(d + o), d + o + 3);
            g_msg_calls++;
        }
        if (changed)
            apply_changed();
    }
    pthread_mutex_unlock(&g_mx);
}

/* Relais de RecieveVmfMsg (VAMFMProxy), appelé dans le fil VmfThread du HMI pour chaque
 * message du tuner. Le message est lu avant l'appel d'origine, qui en modifie les noms.
 * Aucune entrée-sortie ici : l'enregistrement est fait par le fil de fond. */
static int hook_vmf_msg(void *self, int group, int event, const uint8_t *data, int len)
{
    if (group == VMF_GROUP_TUNER && event == 0 && data && (len & 0xffff) > 0) {
        g_msg_tid = my_tid();
        read_names(data, len & 0xffff);
        g_msg_tid = 0;
    }
    if (g_selftest)
        return 0;
    return g_orig_msg(self, group, event, data, len);
}

/* Le relais n'est en place que si le jeu courant est en mode station. */
static void set_msg_hook(void)
{
    int on = g_active && g_set && g_set->mode == MODE_STATION;
    uint32_t want = on ? (uint32_t)(uintptr_t)hook_vmf_msg : HMI_FN_VMF_MSG;

    if (*(volatile uint32_t *)HMI_VT_SLOT_MSG != want) {
        *(volatile uint32_t *)HMI_VT_SLOT_MSG = want;
        memory_barrier();
    }
}

/* Une fois toutes les 2 s, dans le fil de fond : noms restés inchangés assez longtemps. */
static void names_tick(void)
{
    pthread_mutex_lock(&g_mx);
    if (g_set && g_set->mode == MODE_STATION && st_tick(&g_set->st, now_s()))
        apply_changed();
    pthread_mutex_unlock(&g_mx);
}

/* Enregistre ce qui a été appris, au plus une fois par minute sauf « tout de suite ». */
static void learned_save(int right_now)
{
    static char text[LEARNED_MAX]; /* fil de fond seulement */
    char p[200], tmp[200];
    long now = now_s();
    int todo = 0;

    pthread_mutex_lock(&g_mx);
    if (g_set && g_set->mode == MODE_STATION && g_set->st.dirty &&
        (right_now || now - g_saved_s >= LEARNED_SAVE_S)) {
        st_save(&g_set->st, text, sizeof(text));
        g_set->st.dirty = 0;
        todo = 1;
    }
    pthread_mutex_unlock(&g_mx);
    if (!todo)
        return;
    g_saved_s = now;
    state_path(p, sizeof(p), LEARNED);
    state_path(tmp, sizeof(tmp), LEARNED ".tmp");
    if (write_text(tmp, text) < 0 || rename(tmp, p) < 0)
        journal("écriture de %s impossible (%s)", p, strerror(errno));
}

/* Jeu courant de /pss2, avec ce qui a déjà été appris s'il est en mode station. */
static struct logo_set *load_current(void)
{
    char p[200];
    struct logo_set *s;
    uint8_t *txt;
    size_t len;

    state_path(p, sizeof(p), FM_DIR);
    s = set_load(p);
    if (s && s->mode == MODE_STATION) {
        state_path(p, sizeof(p), LEARNED);
        txt = read_file(p, LEARNED_MAX, &len);
        if (txt)
            st_load(&s->st, (char *)txt);
        free(txt);
    }
    return s;
}

/* ------------------------------------------------------------ import */

struct manifest {
    char id[80];
    char action[24];
    struct list list;
};

static void trim(char *s)
{
    char *e;
    while (*s == ' ' || *s == '\t')
        memmove(s, s + 1, strlen(s));
    e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r'))
        *--e = 0;
}

/* manifest.txt : lignes « clé=valeur » : id, action, et celles de list_line. */
static int manifest_parse(char *txt, struct manifest *m)
{
    char *line, *save = NULL;

    memset(m, 0, sizeof(*m));
    for (line = strtok_r(txt, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        char *eq;
        trim(line);
        if (!line[0] || line[0] == '#' || !(eq = strchr(line, '=')))
            continue;
        *eq++ = 0;
        trim(line);
        trim(eq);
        if (!strcmp(line, "id")) {
            snprintf(m->id, sizeof(m->id), "%s", eq);
        } else if (!strcmp(line, "action")) {
            snprintf(m->action, sizeof(m->action), "%s", eq);
        } else {
            list_line(&m->list, line, eq);
        }
    }
    return (m->id[0] && m->action[0]) ? 0 : -1;
}

struct report {                         /* texte construit ligne à ligne : compte rendu, index */
    char text[24576];
    size_t len;
};

static void rep(struct report *r, const char *fmt, ...) __attribute__((format(printf, 2, 3)));

static void rep(struct report *r, const char *fmt, ...)
{
    va_list ap;
    int n;
    if (r->len >= sizeof(r->text) - 1)
        return;
    va_start(ap, fmt);
    n = vsnprintf(r->text + r->len, sizeof(r->text) - r->len, fmt, ap);
    va_end(ap);
    if (n > 0)
        r->len += (size_t)n < sizeof(r->text) - r->len ? (size_t)n : sizeof(r->text) - r->len - 1;
}

static unsigned long free_bytes(const char *path)
{
    struct statvfs v;
    if (statvfs(path, &v) < 0)
        return 0;
    return (unsigned long)v.f_bavail * (unsigned long)v.f_bsize;
}

/* Remplace le jeu courant par celui qu'on vient de préparer dans fm.nouveau. */
static int swap_in_new(void)
{
    char cur[200], neu[200], old[200];

    state_path(cur, sizeof(cur), FM_DIR);
    state_path(neu, sizeof(neu), FM_NEW);
    state_path(old, sizeof(old), FM_OLD);
    remove_dir(old);
    if (file_exists(cur) && rename(cur, old) < 0)
        return -1;
    if (rename(neu, cur) < 0) {
        rename(old, cur);
        return -1;
    }
    sync_dir(g_state);
    return 0;
}

/* Recharge le jeu courant depuis /pss2 et l'applique aux tuiles. */
static void reload_set(void)
{
    struct logo_set *s, *old;

    learned_save(1);
    s = load_current();
    pthread_mutex_lock(&g_mx);
    old = g_set;
    g_set = s;
    set_msg_hook();
    for (int t = 0; t < N_TILES; t++)
        apply_tile(t);
    pthread_mutex_unlock(&g_mx);
    /* Les chaînes de l'ancien jeu restent allouées : des enregistrements peuvent encore
     * y pointer, et une adresse réutilisée tromperait le cache de textures. */
    free(old);
    journal("jeu de logos chargé : %d logo(s), mode %s", s ? s->st.count : 0,
            MODE_NAME[s ? s->mode : MODE_FREQUENCE]);
}

/* « RMC (104.30 MHz) », ou « RMC (sans fréquence) ». */
static const char *entry_name(const struct entry *e, char *out, size_t n)
{
    int f = id_freq(e->id);

    if (f > 0)
        snprintf(out, n, "%s (%d.%02d MHz)", e->label, f / 100, f % 100);
    else
        snprintf(out, n, "%s (sans fréquence)", e->label);
    return out;
}

/* Action « remplacer » : vérifie tous les fichiers puis remplace le jeu en une fois. */
static int import_replace(const char *src, const struct manifest *m, struct report *r)
{
    const struct list *l = &m->list;
    char fmdir[220], neu[200], p[300], fn[48], who[80];
    size_t total = 0;
    int ok = 0, rc = -1;
    uint8_t *bufs[ST_MAX_LOGOS][N_STATES];
    size_t lens[ST_MAX_LOGOS][N_STATES];
    int keep[ST_MAX_LOGOS];
    struct report *index;
    unsigned long avail;

    memset(bufs, 0, sizeof(bufs));
    memset(keep, 0, sizeof(keep));
    if (ci_find(src, "fm", fmdir, sizeof(fmdir)) < 0) {
        rep(r, "ERREUR : dossier fm absent\n");
        return -1;
    }
    index = calloc(1, sizeof(*index));
    if (!index) {
        rep(r, "ERREUR : mémoire insuffisante\n");
        return -1;
    }
    for (int i = 0; i < l->n; i++) {
        int good = 1;
        entry_name(&l->e[i], who, sizeof(who));
        for (int st = 0; good && st < N_STATES; st++) {
            snprintf(fn, sizeof(fn), "%s_%c.bin", l->e[i].id, STATE_CHAR[st]);
            if (ci_find(fmdir, fn, p, sizeof(p)) < 0 ||
                !(bufs[i][st] = read_file(p, rle_max_size(st), &lens[i][st])) ||
                rle_check(bufs[i][st], lens[i][st], hmi_state_w[st], hmi_state_h[st]) < 0) {
                rep(r, "refusé : %s, %s manquant ou invalide\n", who, fn);
                good = 0;
            }
        }
        if (good) {
            size_t sz = lens[i][0] + lens[i][1] + lens[i][2];
            if (total + sz > MAX_SET_BYTES) {
                rep(r, "refusé : %s, jeu de logos trop gros (limite 2 Mo)\n", who);
                good = 0;
            } else {
                total += sz;
            }
        }
        keep[i] = good;
    }
    /* Le jeu d'avant-hier part d'abord : au plus deux jeux sur /pss2 (courant et nouveau). */
    state_path(neu, sizeof(neu), FM_OLD);
    remove_dir(neu);
    avail = free_bytes(g_state);
    if (avail < total + MIN_FREE_AFTER) {
        rep(r, "ERREUR : place insuffisante sur /pss2 (%lu Ko libres, %lu Ko nécessaires)\n",
            avail >> 10, (unsigned long)((total + MIN_FREE_AFTER) >> 10));
        goto out;
    }
    state_path(neu, sizeof(neu), FM_NEW);
    remove_dir(neu);
    if (mkdir(neu, 0755) < 0) {
        rep(r, "ERREUR : création de %s impossible (%s)\n", neu, strerror(errno));
        goto out;
    }
    rep(index, "# rcdlogo %s id=%s\nmode %s\n", RCDLOGO_VERSION, m->id, MODE_NAME[l->mode]);
    for (int i = 0; i < l->n; i++) {
        const struct entry *e = &l->e[i];
        if (!keep[i])
            continue;
        rep(index, "logo %s %s\n", e->id, e->label);
        if (e->words[0])
            rep(index, "mots %s %s\n", e->id, e->words);
        for (int j = 0; j < e->nrds; j++)
            rep(index, "rds %s %s\n", e->id, e->rds[j]);
        for (int st = 0; st < N_STATES; st++) {
            snprintf(fn, sizeof(fn), "%s_%c.bin", e->id, STATE_CHAR[st]);
            if (path_join(p, sizeof(p), neu, fn) < 0 || write_file(p, bufs[i][st], lens[i][st]) < 0) {
                rep(r, "ERREUR : écriture de %s impossible (%s)\n", fn, strerror(errno));
                remove_dir(neu);
                goto out;
            }
            rep(index, "%s %c %u\n", e->id, STATE_CHAR[st], (unsigned)lens[i][st]);
        }
        ok++;
        rep(r, "importé : %s\n", entry_name(e, who, sizeof(who)));
    }
    if (path_join(p, sizeof(p), neu, "index.txt") < 0 || write_file(p, index->text, index->len) < 0) {
        rep(r, "ERREUR : écriture de l'index impossible\n");
        remove_dir(neu);
        goto out;
    }
    sync_dir(neu);
    if (swap_in_new() < 0) {
        rep(r, "ERREUR : remplacement du jeu de logos impossible (%s)\n", strerror(errno));
        goto out;
    }
    rep(r, "%d logo(s) en place (%lu Ko)\n", ok, (unsigned long)(total >> 10));
    journal("import : %d logo(s), %lu Ko, id=%s", ok, (unsigned long)(total >> 10), m->id);
    reload_set();
    rc = 0;
out:
    for (int i = 0; i < l->n; i++)
        for (int st = 0; st < N_STATES; st++)
            free(bufs[i][st]);
    free(index);
    return rc;
}

static int action_clear(struct report *r)
{
    char neu[200], p[220];
    state_path(neu, sizeof(neu), FM_NEW);
    remove_dir(neu);
    if (mkdir(neu, 0755) < 0 || path_join(p, sizeof(p), neu, "index.txt") < 0 ||
        write_text(p, "# vide\n") < 0 || swap_in_new() < 0) {
        rep(r, "ERREUR : effacement impossible (%s)\n", strerror(errno));
        return -1;
    }
    rep(r, "tous les logos sont effacés (le jeu précédent est gardé pour « restaurer »)\n");
    journal("logos effacés");
    reload_set();
    state_path(p, sizeof(p), LEARNED); /* les noms RDS appris partent avec eux */
    unlink(p);
    return 0;
}

static int action_restore(struct report *r)
{
    char cur[200], old[200], tmp[200];
    state_path(cur, sizeof(cur), FM_DIR);
    state_path(old, sizeof(old), FM_OLD);
    state_path(tmp, sizeof(tmp), FM_TMP);
    if (!file_exists(old)) {
        rep(r, "rien à restaurer\n");
        return -1;
    }
    remove_dir(tmp);
    if ((file_exists(cur) && rename(cur, tmp) < 0) || rename(old, cur) < 0) {
        rep(r, "ERREUR : restauration impossible (%s)\n", strerror(errno));
        return -1;
    }
    rename(tmp, old);
    sync_dir(g_state);
    rep(r, "jeu de logos précédent restauré\n");
    journal("jeu précédent restauré");
    reload_set();
    return 0;
}

static int action_disable(struct report *r)
{
    char p[200];
    state_path(p, sizeof(p), "desactive");
    write_text(p, "désactivé depuis une clé USB\n");
    pthread_mutex_lock(&g_mx);
    g_active = 0;
    set_msg_hook();
    pthread_mutex_unlock(&g_mx);
    refresh_all();
    rep(r, "rcdlogo désactivé : tuiles d'origine dès maintenant, HMI d'origine seul au prochain "
           "démarrage. Pour réactiver : réinstaller le paquet d'installation.\n");
    journal("désactivé depuis une clé USB");
    return 0;
}

/* Noms RDS reçus, fréquence par fréquence, avec le logo choisi (g_mx verrouillé). */
static void report_names(struct report *r, const struct stations *s)
{
    int n = 0;

    rep(r, "\nNoms RDS reçus\n");
    for (int k = 0; k < ST_SLOTS; k++) {
        const char *ps = s->heard[k][0] ? s->heard[k] : s->ps[k];
        int f = ST_F_MIN + k * ST_F_STEP, i = st_logo_of(s, f);
        if (!ps[0])
            continue;
        rep(r, "  %3d.%02d MHz  %-8s  -> %s\n", f / 100, f % 100, ps, i < 0 ? "pas de logo" : s->logo[i].label);
        n++;
    }
    if (!n)
        rep(r, "  aucun pour l'instant (messages du tuner lus : %u)\n", g_msg_calls);
    rep(r, "\nStations de la liste\n");
    for (int i = 0; i < s->count; i++) {
        const struct st_logo *l = &s->logo[i];
        rep(r, "  %s : %s%s", l->label, l->confirmed ? "déjà reconnue par son nom" : "pas encore reconnue par son nom",
            l->varies ? ", nom défilant" : "");
        for (int j = 0; j < l->nlearned; j++)
            rep(r, "%s%s", j ? ", " : ", nom appris : ", l->learned[j]);
        rep(r, "\n");
    }
}

static void report_state(struct report *r)
{
    char p[200];
    rep(r, "\nÉtat\n");
    rep(r, "  version : rcdlogo %s, HMI 5614 reconnu : %s\n", RCDLOGO_VERSION, g_ready ? "oui" : "non");
    rep(r, "  espace libre sur /pss2 : %lu Ko\n", free_bytes(g_state) >> 10);
    pthread_mutex_lock(&g_mx);
    rep(r, "  logos en place : %d, mode : %s, mode sonde : %s, actif : %s\n", g_set ? g_set->st.count : 0,
        MODE_NAME[g_set ? g_set->mode : MODE_FREQUENCE], g_probe ? "oui" : "non", g_active ? "oui" : "non");
    rep(r, "  fréquences vues sur les tuiles :");
    for (int t = 0; t < N_TILES; t++) {
        if (g_tile_freq[t])
            rep(r, " %d=%d.%d", t + 1, g_tile_freq[t] / 100, (g_tile_freq[t] % 100) / 10);
        else
            rep(r, " %d=-", t + 1);
    }
    rep(r, "\n  appels de SetText vus : %u\n", g_hook_calls);
    if (g_set && g_set->mode == MODE_STATION)
        report_names(r, &g_set->st);
    pthread_mutex_unlock(&g_mx);
    state_path(p, sizeof(p), "plantage");
    if (file_exists(p))
        rep(r, "  ATTENTION : un plantage dans rcdlogo a été noté (%s)\n", p);
}

/* Traite un dossier d'import : le dossier RCDLOGO d'une clé (key = 1, compte rendu écrit
 * dessus) ou celui du paquet. L'identifiant du paquet est retenu à part : son dossier est relu
 * à chaque démarrage et ne doit pas défaire ce qu'une clé a changé depuis. */
static void import_dir(const char *src, int key)
{
    char p[300], last[200], pkg[200];
    struct manifest m;
    struct report *r;
    uint8_t *txt, *prev;
    size_t len, plen;
    int done = 0;

    if (ci_find(src, "manifest.txt", p, sizeof(p)) < 0)
        return;
    txt = read_file(p, 16384, &len);
    if (!txt)
        return;
    r = calloc(1, sizeof(*r));
    if (!r) {
        free(txt);
        return;
    }
    rep(r, "rcdlogo %s — dossier %s\n\n", RCDLOGO_VERSION, src);
    if (manifest_parse((char *)txt, &m) < 0) {
        rep(r, "ERREUR : manifest.txt illisible (id et action obligatoires)\n");
        goto end;
    }
    state_path(last, sizeof(last), "dernier_import");
    state_path(pkg, sizeof(pkg), "import_paquet");
    prev = read_file(key ? last : pkg, 256, &plen);
    if (prev) {
        trim((char *)prev);
        done = !strcmp((char *)prev, m.id);
        free(prev);
    }
    rep(r, "action : %s, identifiant : %s\n", m.action, m.id);
    if (done) {
        rep(r, "déjà traité : rien à faire (l'outil PC crée un nouvel identifiant à chaque export)\n");
    } else if (!g_ready) {
        rep(r, "ERREUR : HMI non reconnu, rien n'est fait\n");
    } else {
        int rc;
        journal("import depuis %s : action %s, id %s", src, m.action, m.id);
        if (!strcmp(m.action, "remplacer"))
            rc = import_replace(src, &m, r);
        else if (!strcmp(m.action, "effacer"))
            rc = action_clear(r);
        else if (!strcmp(m.action, "restaurer"))
            rc = action_restore(r);
        else if (!strcmp(m.action, "desactiver"))
            rc = action_disable(r);
        else {
            rep(r, "ERREUR : action inconnue\n");
            rc = -1;
        }
        if (rc == 0) {
            write_text(last, m.id);
            if (!key)
                write_text(pkg, m.id);
            rep(r, "\nTerminé. Les logos s'affichent au prochain rafraîchissement de l'écran radio\n"
                   "(par exemple : passer sur MEDIA puis revenir sur RADIO).\n");
        }
    }
end:
    report_state(r);
    if (key && path_join(p, sizeof(p), src, "resultat.txt") == 0)
        write_file(p, r->text, r->len); /* sans effet si la clé est en lecture seule */
    free(r);
    free(txt);
}

/* Logos apportés par le paquet d'installation, au démarrage. */
static void import_package(void)
{
    char src[200];
    snprintf(src, sizeof(src), "%s/import", g_opt);
    import_dir(src, 0);
}

/* --------------------------------------------------- clés USB et cartes SD */

#define MAX_MOUNTS 8

struct seen_mount {
    char dev[64];
    char dir[160];
};

static int mount_is_media(const struct mntent *e)
{
    return !strncmp(e->mnt_fsname, "/dev/sd", 7) || !strncmp(e->mnt_fsname, "/dev/mmcblk", 11);
}

static void poll_mounts(struct seen_mount *seen, int *nseen)
{
    struct seen_mount now[MAX_MOUNTS];
    int nnow = 0;
    struct mntent ent, *e;
    char buf[512];
    FILE *f = setmntent("/proc/mounts", "r");

    if (!f)
        return;
    while (nnow < MAX_MOUNTS && (e = getmntent_r(f, &ent, buf, sizeof(buf))) != NULL) {
        if (!mount_is_media(e) || !strncmp(e->mnt_dir, "/sysupdate", 10))
            continue;
        snprintf(now[nnow].dev, sizeof(now[0].dev), "%s", e->mnt_fsname);
        snprintf(now[nnow].dir, sizeof(now[0].dir), "%s", e->mnt_dir);
        nnow++;
    }
    endmntent(f);
    for (int i = 0; i < nnow; i++) {
        int known = 0;
        char src[220];
        for (int j = 0; j < *nseen; j++)
            if (!strcmp(seen[j].dev, now[i].dev) && !strcmp(seen[j].dir, now[i].dir))
                known = 1;
        if (known)
            continue;
        if (ci_find(now[i].dir, "RCDLOGO", src, sizeof(src)) == 0) {
            journal("support détecté : %s sur %s", now[i].dev, now[i].dir);
            import_dir(src, 1);
        }
    }
    memcpy(seen, now, sizeof(now[0]) * (size_t)nnow);
    *nseen = nnow;
}

/* -------------------------------------------------------- fil de fond */

static void *background(void *arg)
{
    char p[200];
    struct seen_mount seen[MAX_MOUNTS];
    int nseen = 0, confirmed = 0;
    unsigned elapsed = 0;

    (void)arg;
    g_bg_tid = my_tid();
    if (g_ready)
        import_package();
    for (;;) {
        if (!confirmed && elapsed >= CONFIRM_SECONDS) {
            /* Démarrage confirmé : le lanceur remet son compteur d'essais à zéro. */
            state_path(p, sizeof(p), "essais");
            write_text(p, "");
            confirmed = 1;
            journal("démarrage confirmé (%u appels de SetText vus)", g_hook_calls);
        }
        if (g_ready) {
            poll_mounts(seen, &nseen);
            names_tick();
            learned_save(0);
        }
        sleep(POLL_SECONDS);
        elapsed += POLL_SECONDS;
    }
    return NULL;
}

/* ----------------------------------------------- plantage dans notre code */

static struct sigaction g_old_sa[32];

/* Plantage du HMI : le marqueur « plantage » fait démarrer le HMI d'origine seul au
 * prochain démarrage, jusqu'à la réinstallation du paquet. Il est posé si le plantage
 * survient dans un fil de la bibliothèque, ou dans n'importe quel fil moins de
 * CRASH_WINDOW_S secondes après la pose d'un logo (le chargeur d'images du HMI lit alors
 * nos fichiers). Un plantage sans rapport avec rcdlogo, plus tard, ne le pose pas. */
static void on_fatal(int sig, siginfo_t *si, void *uc)
{
    static const char dans_lib[] = "plantage dans rcdlogo\n";
    static const char apres_logo[] = "plantage du HMI peu après la pose d'un logo\n";
    pid_t tid = my_tid();
    long now = mono_s(), last = g_last_logo_s;
    int ours = (g_lib_tid && g_lib_tid == tid) || (g_msg_tid && g_msg_tid == tid) || (g_bg_tid && g_bg_tid == tid);
    int recent = last >= 0 && now >= 0 && now - last <= CRASH_WINDOW_S;
    if (ours || recent) {
        char p[200];
        int fd;
        state_path(p, sizeof(p), "plantage");
        fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (fd >= 0) {
            if (ours)
                (void)!write(fd, dans_lib, sizeof(dans_lib) - 1);
            else
                (void)!write(fd, apres_logo, sizeof(apres_logo) - 1);
            close(fd);
        }
    }
    if (sig > 0 && sig < 32 && (g_old_sa[sig].sa_flags & SA_SIGINFO) && g_old_sa[sig].sa_sigaction) {
        g_old_sa[sig].sa_sigaction(sig, si, uc);
        return;
    }
    if (sig > 0 && sig < 32 && g_old_sa[sig].sa_handler != SIG_DFL && g_old_sa[sig].sa_handler != SIG_IGN &&
        g_old_sa[sig].sa_handler) {
        g_old_sa[sig].sa_handler(sig);
        return;
    }
    signal(sig, SIG_DFL);
    raise(sig);
}

static void install_crash_marker(void)
{
    static const int sigs[] = {SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT};
    for (size_t i = 0; i < sizeof(sigs) / sizeof(sigs[0]); i++) {
        struct sigaction sa;
        memset(&sa, 0, sizeof(sa));
        sa.sa_sigaction = on_fatal;
        sa.sa_flags = SA_SIGINFO | SA_RESETHAND | SA_NODEFER;
        sigemptyset(&sa.sa_mask);
        sigaction(sigs[i], &sa, &g_old_sa[sigs[i]]);
    }
}

/* ------------------------------------------- identité et modification */

static int check_identity(char *why, size_t n)
{
    char exe[256];
    ssize_t l;
    struct stat st;

    l = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (l <= 0) {
        snprintf(why, n, "readlink /proc/self/exe");
        return -1;
    }
    exe[l] = 0;
    if (l < 4 || strcmp(exe + l - 4, "/hmi") || stat(exe, &st) < 0 || (uint32_t)st.st_size != HMI_EXE_SIZE) {
        snprintf(why, n, "exécutable inattendu : %s", exe);
        return -1;
    }
    if (memcmp((const void *)0x8000u, "\177ELF", 4)) {
        snprintf(why, n, "en-tête ELF absent en 0x8000");
        return -1;
    }
    for (size_t i = 0; i < sizeof(hmi_code_sig) / sizeof(hmi_code_sig[0]); i++)
        if (memcmp((const void *)hmi_code_sig[i].addr, hmi_code_sig[i].bytes, HMI_SIG_LEN)) {
            snprintf(why, n, "code différent en 0x%08lx", (unsigned long)hmi_code_sig[i].addr);
            return -1;
        }
    if (*(const uint32_t *)HMI_VT_SLOT_STR != HMI_FN_SETTEXT_STR ||
        *(const uint32_t *)HMI_VT_SLOT_ID != HMI_FN_SETTEXT_ID) {
        snprintf(why, n, "vtable de VTunerPresetsBar différente");
        return -1;
    }
    if (*(const uint32_t *)HMI_VT_SLOT_MSG != HMI_FN_VMF_MSG) {
        snprintf(why, n, "vtable de VAMFMProxy différente");
        return -1;
    }
    for (int st = 0; st < N_STATES; st++)
        if (strcmp((const char *)hmi_path_addr[st], hmi_path_text[st])) {
            snprintf(why, n, "chaîne de chemin différente (%d)", st);
            return -1;
        }
    for (int t = 0; t < N_TILES; t++)
        for (int st = 0; st < N_STATES; st++) {
            const struct img_rec *r = rec_of(hmi_tile_rec[t][st]);
            if (r->format != 0x41 || (r->flags & 0x7f) != 2 || r->w != hmi_state_w[st] ||
                r->h != hmi_state_h[st] || r->size != hmi_state_size[st] ||
                (uintptr_t)r->path != hmi_path_addr[st]) {
                snprintf(why, n, "enregistrement d'image %u différent", hmi_tile_rec[t][st]);
                return -1;
            }
        }
    return 0;
}

static int make_writable(uintptr_t lo, uintptr_t hi)
{
    uintptr_t pg = (uintptr_t)sysconf(_SC_PAGESIZE);
    uintptr_t a = lo & ~(pg - 1), b = (hi + pg - 1) & ~(pg - 1);
    return mprotect((void *)a, b - a, PROT_READ | PROT_WRITE);
}

static int patch_hmi(char *why, size_t n)
{
    uintptr_t lo = UINTPTR_MAX, hi = 0;

    for (int t = 0; t < N_TILES; t++)
        for (int st = 0; st < N_STATES; st++) {
            uintptr_t a = (uintptr_t)rec_of(hmi_tile_rec[t][st]);
            lo = a < lo ? a : lo;
            hi = a + sizeof(struct img_rec) > hi ? a + sizeof(struct img_rec) : hi;
        }
    if (make_writable(lo, hi) < 0 || make_writable(HMI_VT_SLOT_STR, HMI_VT_SLOT_ID + 4) < 0 ||
        make_writable(HMI_VT_SLOT_MSG, HMI_VT_SLOT_MSG + 4) < 0) {
        snprintf(why, n, "mprotect : %s", strerror(errno));
        return -1;
    }
    g_orig_str = (settext_fn)HMI_FN_SETTEXT_STR;
    g_orig_id = (settext_fn)HMI_FN_SETTEXT_ID;
    g_orig_msg = (recvmsg_fn)HMI_FN_VMF_MSG;
    *(volatile uint32_t *)HMI_VT_SLOT_STR = (uint32_t)(uintptr_t)hook_settext_str;
    *(volatile uint32_t *)HMI_VT_SLOT_ID = (uint32_t)(uintptr_t)hook_settext_id;
    memory_barrier();
    return 0;
}

/* Termine un échange de dossiers interrompu par une coupure d'alimentation. */
static void recover_dirs(void)
{
    char cur[200], neu[200], old[200], tmp[200], p[220];
    state_path(cur, sizeof(cur), FM_DIR);
    state_path(neu, sizeof(neu), FM_NEW);
    state_path(old, sizeof(old), FM_OLD);
    state_path(tmp, sizeof(tmp), FM_TMP);
    if (!file_exists(cur)) {
        if (path_join(p, sizeof(p), neu, "index.txt") == 0 && file_exists(p))
            rename(neu, cur);
        else if (file_exists(tmp))
            rename(tmp, cur);
        else if (file_exists(old))
            rename(old, cur);
    }
    remove_dir(neu);
}

/* ------------------------------------------------------------ autotest */

struct fake_qstring_data {      /* QString::Data de Qt 4.7 */
    int ref, alloc, size;
    uint16_t *data;
    uint16_t bits;
    uint16_t array[24];
};
_Static_assert(__builtin_offsetof(struct fake_qstring_data, array) == 18, "QString::Data");

static int selftest_tile(int t, const char *text, int want_freq, int fail)
{
    struct fake_qstring_data d;
    void *qs = &d;
    settext_fn fn = (settext_fn)(uintptr_t)(*(volatile uint32_t *)HMI_VT_SLOT_STR);
    size_t i;

    memset(&d, 0, sizeof(d));
    for (i = 0; text[i] && i < 23; i++)
        d.array[i] = (unsigned char)text[i];
    d.array[i++] = ' ';
    d.array[i++] = 0xF848; /* glyphe « MHz » de la police VW */
    d.size = (int)i;
    d.alloc = (int)i;
    d.ref = 1;
    d.data = d.array;
    fn((void *)0x1, t, &qs, 0);
    if (g_tile_freq[t] != want_freq) {
        fprintf(stderr, "AUTOTEST tuile %d : fréquence %d au lieu de %d\n", t + 1, g_tile_freq[t], want_freq);
        fail++;
    }
    return fail;
}

static int selftest_check(int t, int want_logo, int fail)
{
    for (int st = 0; st < N_STATES; st++) {
        const struct img_rec *r = rec_of(hmi_tile_rec[t][st]);
        int is_orig = (uintptr_t)r->path == hmi_path_addr[st] && r->size == hmi_state_size[st];
        if (want_logo == is_orig) {
            fprintf(stderr, "AUTOTEST tuile %d état %c : chemin %s taille %u\n", t + 1, STATE_CHAR[st], r->path,
                    (unsigned)r->size);
            fail++;
        } else {
            fprintf(stderr, "  tuile %2d %c -> %s (%u octets)\n", t + 1, STATE_CHAR[st], r->path, (unsigned)r->size);
        }
    }
    return fail;
}

/* Chargeur d'images du HMI, exécuté tel quel sous qemu : ses appels OpenGL ES passent
 * par la GOT du HMI, où l'autotest met des fonctions qui capturent les pixels envoyés à
 * glTexImage2D. On vérifie ainsi que le code du HMI décode nos fichiers en exactement
 * les pixels composés sur le PC. */
typedef void *(*load_texture_fn)(const struct img_rec *rec, int wrap, int from_memory, int key, void *entry);

static uint8_t *g_cap;
static int g_cap_calls, g_cap_w, g_cap_h;
static unsigned g_cap_fmt, g_cap_type;

static void gl_rien(void)
{
}

static void gl_gen(int n, unsigned *ids)
{
    for (int i = 0; i < n; i++)
        ids[i] = 7;
}

static void gl_teximage(unsigned target, int level, int ifmt, int w, int h, int border, unsigned fmt,
                        unsigned type, const void *px)
{
    g_cap_calls++;
    g_cap_w = w;
    g_cap_h = h;
    g_cap_fmt = fmt;
    g_cap_type = type;
    free(g_cap);
    g_cap = NULL;
    if (px && w > 0 && h > 0 && (g_cap = malloc((size_t)w * h * 4)))
        memcpy(g_cap, px, (size_t)w * h * 4);
}

static void selftest_gl_stubs(void)
{
    for (size_t i = 0; i < sizeof(hmi_gl_got) / sizeof(hmi_gl_got[0]); i++) {
        uintptr_t fn = (uintptr_t)gl_rien;
        if (!strcmp(hmi_gl_got[i].name, "glGenTextures"))
            fn = (uintptr_t)gl_gen;
        else if (!strcmp(hmi_gl_got[i].name, "glTexImage2D"))
            fn = (uintptr_t)gl_teximage;
        *(volatile uintptr_t *)hmi_gl_got[i].got = fn;
    }
}

/* Charge un enregistrement avec le chargeur du HMI ; compare aux pixels attendus (fichier
 * RGBA brut), ou vérifie le refus si expect est NULL. Retourne le nombre d'erreurs. */
static int selftest_load(const char *what, const struct img_rec *r, const char *expect)
{
    uint32_t entry[16];
    uint8_t *want;
    size_t wlen = 0;
    void *res;

    memset(entry, 0, sizeof(entry));
    g_cap_calls = 0;
    res = ((load_texture_fn)(uintptr_t)HMI_FN_LOAD_TEXTURE)(r, 0x812f, 0, 1, entry);
    if (!expect) {
        if (res || g_cap_calls) {
            fprintf(stderr, "AUTOTEST chargeur %s : fichier invalide accepté\n", what);
            return 1;
        }
        fprintf(stderr, "AUTOTEST chargeur %s : refusé par le HMI, rien envoyé au GPU (attendu)\n", what);
        return 0;
    }
    if (res != entry || g_cap_calls != 1 || !g_cap || g_cap_w != r->w || g_cap_h != r->h ||
        g_cap_fmt != 0x1908 /* GL_RGBA */ || g_cap_type != 0x1401 /* GL_UNSIGNED_BYTE */) {
        fprintf(stderr, "AUTOTEST chargeur %s : échec (résultat %p, %d envoi(s), %dx%d)\n", what, res,
                g_cap_calls, g_cap_w, g_cap_h);
        return 1;
    }
    want = read_file(expect, 1u << 20, &wlen);
    if (!want || wlen != (size_t)r->w * r->h * 4 || memcmp(want, g_cap, wlen)) {
        fprintf(stderr, "AUTOTEST chargeur %s : pixels différents de %s\n", what, expect);
        free(want);
        return 1;
    }
    free(want);
    fprintf(stderr, "AUTOTEST chargeur %s : %dx%d, pixels identiques aux attendus\n", what, r->w, r->h);
    return 0;
}

static int selftest_loader(const char *dir)
{
    static const char *const states = "npa";
    char p[256];
    int fail = 0;

    selftest_gl_stubs();
    for (int st = 0; st < N_STATES; st++) {
        char what[64];
        /* tuile 1 : logo de 104.3 posé par l'autotest des relais */
        snprintf(what, sizeof(what), "tuile 1 état %c (logo)", states[st]);
        snprintf(p, sizeof(p), "%s/10430_%c.rgba", dir, states[st]);
        fail += selftest_load(what, rec_of(hmi_tile_rec[0][st]), p);
        /* tuile 3 : 101.1 sans logo, fond d'origine du HMI (chemin relatif à /opt) */
        snprintf(what, sizeof(what), "tuile 3 état %c (origine)", states[st]);
        snprintf(p, sizeof(p), "%s/origine_%c.rgba", dir, states[st]);
        fail += selftest_load(what, rec_of(hmi_tile_rec[2][st]), p);
    }
    {
        /* fichier tronqué : le HMI doit le refuser sans rien envoyer au GPU */
        struct img_rec r = *rec_of(hmi_tile_rec[0][0]);
        snprintf(p, sizeof(p), "%s/tronque.bin", dir);
        r.path = p;
        fail += selftest_load("fichier tronqué", &r, NULL);
    }
    return fail;
}

/* Mode station : messages du tuner fabriqués, passés par l'entrée de vtable comme le fait
 * VmfThread, à une adresse non alignée comme dans le HMI. */
static void selftest_msg(const uint8_t *m, int len)
{
    static uint32_t buf[128];
    uint8_t *d = (uint8_t *)buf + 2;
    recvmsg_fn fn = (recvmsg_fn)(uintptr_t)(*(volatile uint32_t *)HMI_VT_SLOT_MSG);

    memcpy(d, m, (size_t)len);
    if (fn == hook_vmf_msg) /* l'original, lui, a besoin d'un HMI démarré */
        fn((void *)0x1, VMF_GROUP_TUNER, 0, d, len);
}

static void selftest_name(uint8_t *e, int freq, const char *ps)
{
    e[0] = (uint8_t)freq;
    e[1] = (uint8_t)(freq >> 8);
    memset(e + 3, ' ', ST_PS);
    memcpy(e + 3, ps, strlen(ps));
}

static void selftest_current(int freq, const char *ps, int band)
{
    uint8_t m[MSG_CURRENT_LEN + 2] = {MSG_CURRENT};

    memset(m + 3, ' ', ST_PS);
    memcpy(m + 3, ps, strlen(ps));
    m[1] = (uint8_t)freq;
    m[2] = (uint8_t)(freq >> 8);
    m[11] = (uint8_t)band;
    selftest_msg(m, MSG_CURRENT_LEN);
}

static void selftest_listed(int freq, const char *ps)
{
    uint8_t m[434] = {MSG_LIST, MSG_LIST_FM};

    selftest_name(m + 2, 9640, "ENTETE"); /* la première fiche est un en-tête, à ignorer */
    selftest_name(m + 2 + 7 * MSG_LIST_ENTRY, freq, ps);
    selftest_msg(m, sizeof(m));
}

/* La tuile montre-t-elle les images de cette station (NULL : le fond d'origine) ? */
static int selftest_shows(const char *step, int t, const char *id)
{
    int fail = 0;

    for (int st = 0; st < N_STATES; st++) {
        const struct img_rec *r = rec_of(hmi_tile_rec[t][st]);
        char want[32];
        const char *base = strrchr(r->path, '/');
        snprintf(want, sizeof(want), "/%s_%c.bin", id ? id : "", STATE_CHAR[st]);
        if (id ? !base || strcmp(base, want) : (uintptr_t)r->path != hmi_path_addr[st]) {
            fprintf(stderr, "AUTOTEST station, %s : tuile %d état %c montre %s\n", step, t + 1, STATE_CHAR[st],
                    r->path);
            fail = 1;
        }
    }
    if (!fail)
        fprintf(stderr, "AUTOTEST station, %s : tuile %d -> %s\n", step, t + 1, id ? id : "fond d'origine");
    return fail;
}

static int selftest_slot(const char *step, int want_hook)
{
    int hook = *(volatile uint32_t *)HMI_VT_SLOT_MSG == (uint32_t)(uintptr_t)hook_vmf_msg;

    if (hook == want_hook && (hook || *(volatile uint32_t *)HMI_VT_SLOT_MSG == HMI_FN_VMF_MSG))
        return 0;
    fprintf(stderr, "AUTOTEST station, %s : entrée de vtable de VAMFMProxy inattendue\n", step);
    return 1;
}

/* usb : clé en mode station (RMC 104.3, RTL2 96.4, une station « s90 » sans fréquence dont le
 * nom RDS est SANSFREQ) ; retour : la même liste en mode frequence. */
static int selftest_station(const char *usb, const char *retour)
{
    static const uint8_t court[] = {MSG_CURRENT, 0x7e, 0x27}, liste[20] = {MSG_LIST, MSG_LIST_FM};
    int fail = selftest_slot("mode frequence", 0);
    unsigned calls;

    import_dir(usb, 1);
    fail += selftest_slot("après l'import", 1);
    fail = selftest_tile(0, "104.3", 10430, fail);
    fail = selftest_tile(2, "101.1", 10110, fail); /* fréquences absentes de la liste */
    fail = selftest_tile(3, "103.9", 10390, fail);
    fail = selftest_tile(4, "102.2", 10220, fail);
    fail += selftest_shows("aucun nom reçu", 0, "10430");
    fail += selftest_shows("aucun nom reçu", 2, NULL);
    selftest_current(10110, "", 0);
    fail += selftest_shows("nom vide", 2, NULL);
    selftest_current(10110, "RMC", 0);
    fail += selftest_shows("RMC reçu sur 101.1", 2, "10430");
    if (rec_of(hmi_tile_rec[2][0])->path != rec_of(hmi_tile_rec[0][0])->path)
        fail += selftest_shows("même texture pour 101.1 et 104.3", 2, "?");
    selftest_listed(10390, "RTL2");
    fail += selftest_shows("RTL2 vu sur 103.9 dans la liste", 3, "9640");
    selftest_listed(10220, "SANSFREQ");
    fail += selftest_shows("station sans fréquence vue sur 102.2", 4, "s90");
    selftest_current(10430, "VIRGIN", 0);
    fail += selftest_shows("VIRGIN sur 104.3, moins de 30 s", 0, "10430");
    g_clock_shift += ST_FIXED_S;
    names_tick();
    fail += selftest_shows("VIRGIN sur 104.3, 30 s plus tard", 0, NULL);
    selftest_current(1044, "RMC", 3);
    fail += selftest_shows("passage en AM", 0, NULL);
    calls = g_msg_calls;
    selftest_msg(court, sizeof(court));
    selftest_msg(liste, sizeof(liste));
    if (g_msg_calls != calls + 1) { /* le trop court est ignoré, la liste vide est lue */
        fprintf(stderr, "AUTOTEST station : message tronqué mal traité\n");
        fail++;
    }
    /* redémarrage : ce qui a été appris est relu dans /pss2 */
    reload_set();
    fail += selftest_shows("après rechargement", 0, NULL);
    fail += selftest_shows("après rechargement", 2, "10430");
    fail += selftest_shows("après rechargement", 3, "9640");
    selftest_current(10430, "RMC", 0);
    fail += selftest_shows("RMC de retour sur 104.3", 0, "10430");
    import_dir(usb, 1); /* déjà traité : compte rendu avec les noms reçus */
    import_dir(retour, 1);
    fail += selftest_slot("retour au mode frequence", 0);
    selftest_current(10110, "RMC", 0);
    fail += selftest_shows("retour au mode frequence", 0, "10430");
    fail += selftest_shows("retour au mode frequence", 2, NULL);
    return fail;
}

/* Lancé sous qemu par test/autotest.sh : vrai HMI, vraie glibc 2.13, mêmes adresses. */
static void selftest(void)
{
    const char *usb = getenv("RCDLOGO_AUTOTEST_USB");
    settext_fn id_fn = (settext_fn)(uintptr_t)(*(volatile uint32_t *)HMI_VT_SLOT_ID);
    int fail = 0;

    fprintf(stderr, "AUTOTEST : HMI reconnu, vtable modifiée (62 -> %p, 63 -> %p)\n",
            (void *)hook_settext_str, (void *)hook_settext_id);
    import_package();
    if (usb)
        import_dir(usb, 1);
    fprintf(stderr, "AUTOTEST : %d logo(s) chargé(s)\n", g_set ? g_set->st.count : 0);
    fail = selftest_tile(0, "104.3", 10430, fail);
    fail = selftest_tile(1, "95.9", 9590, fail);
    fail = selftest_tile(2, "101.1", 10110, fail); /* fréquence sans logo dans le jeu */
    fail = selftest_tile(3, "106.1", 10610, fail);
    fail = selftest_check(0, 1, fail);
    fail = selftest_check(1, 1, fail);
    fail = selftest_check(2, 0, fail);
    fail = selftest_check(3, 1, fail);
    /* tuile vidée par l'entrée 63 */
    id_fn((void *)0x1, 1, (const void *)0x1aa4d, 0);
    fail = selftest_check(1, 0, fail);
    if (g_tile_freq[1] != 0)
        fail++;
    /* même fréquence que la tuile 1 : même chaîne, donc même texture en cache */
    fail = selftest_tile(5, "104.3", 10430, fail);
    if (rec_of(hmi_tile_rec[5][0])->path != rec_of(hmi_tile_rec[0][0])->path) {
        fprintf(stderr, "AUTOTEST : deux tuiles de même fréquence n'ont pas la même chaîne\n");
        fail++;
    }
    if (getenv("RCDLOGO_AUTOTEST_ATTENDU"))
        fail += selftest_loader(getenv("RCDLOGO_AUTOTEST_ATTENDU"));
    if (usb && getenv("RCDLOGO_AUTOTEST_STATION"))
        fail += selftest_station(getenv("RCDLOGO_AUTOTEST_STATION"), usb);
    fprintf(stderr, "AUTOTEST %s (%d erreur(s))\n", fail ? "ÉCHEC" : "OK", fail);
    if (!fail && getenv("RCDLOGO_AUTOTEST_PLANTAGE")) {
        /* Plantage simulé dans le fil principal, hors de nos relais, juste après la pose
         * des logos : le marqueur doit être écrit avant que le processus ne meure. */
        install_crash_marker();
        if (!strcmp(getenv("RCDLOGO_AUTOTEST_PLANTAGE"), "message")) { /* dans le relais des messages */
            g_last_logo_s = -1;
            g_msg_tid = my_tid();
        }
        fprintf(stderr, "AUTOTEST : plantage simulé (SIGSEGV)\n");
        raise(SIGSEGV);
        _exit(4);
    }
    _exit(fail ? 1 : 0);
}

/* -------------------------------------------------------- initialisation */

__attribute__((constructor)) static void rcdlogo_init(void)
{
    char why[160], p[200];
    const char *test = getenv("RCDLOGO_AUTOTEST");

    if (test && *test) {
        /* Autotest : dossiers redirigés, jamais utilisé sur l'autoradio. */
        g_selftest = 1;
        snprintf(g_state, sizeof(g_state), "%s", test);
        if (getenv("RCDLOGO_AUTOTEST_OPT"))
            snprintf(g_opt, sizeof(g_opt), "%s", getenv("RCDLOGO_AUTOTEST_OPT"));
    }
    unsetenv("LD_PRELOAD"); /* les programmes lancés par le HMI ne chargent pas la bibliothèque */
    if (check_identity(why, sizeof(why)) < 0) {
        journal("rcdlogo %s inactif : %s", RCDLOGO_VERSION, why);
        if (g_selftest) {
            fprintf(stderr, "AUTOTEST ÉCHEC : %s\n", why);
            _exit(2);
        }
        return;
    }
    state_path(p, sizeof(p), "desactive");
    if (file_exists(p)) {
        journal("rcdlogo %s inactif : fichier desactive présent", RCDLOGO_VERSION);
        return;
    }
    if (patch_hmi(why, sizeof(why)) < 0) {
        journal("rcdlogo %s inactif : %s", RCDLOGO_VERSION, why);
        if (g_selftest)
            _exit(3);
        return;
    }
    g_ready = 1;
    if (!g_selftest)
        install_crash_marker();
    recover_dirs();
    for (int t = 0; t < N_TILES; t++)
        g_tile_logo[t] = -1;
    g_probe = probe_load();
    g_set = load_current();
    set_msg_hook();
    journal("rcdlogo %s actif : %d logo(s), mode %s%s", RCDLOGO_VERSION, g_set ? g_set->st.count : 0,
            MODE_NAME[g_set ? g_set->mode : MODE_FREQUENCE], g_probe ? ", mode sonde" : "");
    if (g_selftest)
        selftest();
    {
        pthread_t th;
        pthread_attr_t a;
        pthread_attr_init(&a);
        pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
        pthread_attr_setstacksize(&a, 128 * 1024);
        if (pthread_create(&th, &a, background, NULL) != 0)
            journal("fil de fond non créé");
        pthread_attr_destroy(&a);
    }
}
