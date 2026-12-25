/* stations — voir stations.h pour les règles. */
#define _GNU_SOURCE
#include "stations.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ----------------------------------------------------------------- noms */

int st_slot(int f)
{
    if (f < ST_F_MIN || f > ST_F_MAX || (f - ST_F_MIN) % ST_F_STEP)
        return -1;
    return (f - ST_F_MIN) / ST_F_STEP;
}

static int slot_freq(int k)
{
    return ST_F_MIN + k * ST_F_STEP;
}

static int is_digit(char c)
{
    return c >= '0' && c <= '9';
}

/* Forme comparable d'un nom : lettres et chiffres ASCII, en majuscules. « RTL 2 » = « RTL2 ». */
void st_norm(char *out, size_t n, const char *in)
{
    size_t i = 0;

    for (; *in && i + 1 < n; in++) {
        char c = *in;
        if (c >= 'a' && c <= 'z')
            c = (char)(c - 'a' + 'A');
        if ((c >= 'A' && c <= 'Z') || is_digit(c))
            out[i++] = c;
    }
    out[i] = 0;
}

/* Nom RDS tel que reçu (8 octets) -> chaîne sans espaces aux bouts. */
static void ps_text(char out[ST_PS + 1], const uint8_t *in)
{
    int n = 0, end = 0;

    for (int i = 0; i < ST_PS; i++) {
        char c = (in[i] > 0x20 && in[i] < 0x7f) ? (char)in[i] : ' ';
        if (c == ' ' && n == 0)
            continue;
        out[n++] = c;
        if (c != ' ')
            end = n;
    }
    out[end] = 0;
}

static int same_digits(const char *a, const char *b)
{
    for (;;) {
        while (*a && !is_digit(*a))
            a++;
        while (*b && !is_digit(*b))
            b++;
        if (*a != *b)
            return 0;
        if (!*a)
            return 1;
        a++;
        b++;
    }
}

/* Toutes les lettres de p se suivent-elles, dans l'ordre, dans s, en partant de s[0] ? */
static int abbreviates(const char *p, const char *s)
{
    if (*p != *s)
        return 0;
    while (*p && *s) {
        if (*p == *s)
            p++;
        s++;
    }
    return !*p;
}

/* Un nom reçu peut-il être celui d'une station dont on connaît le nom complet ? Sert
 * seulement sur la fréquence de cette station : « INTER » ou « FRINTER » pour « FRANCE
 * INTER », « NOSTALGI » pour « NOSTALGIE », « ICIRCFM » pour « RCFM ». p : forme comparable. */
int st_compatible(const char *words, const char *p)
{
    char full[ST_LABEL];
    size_t np = strlen(p), nf;
    int cut = strlen(words) > ST_PS; /* trop long pour un nom RDS : forcément abrégé */
    const char *w;

    st_norm(full, sizeof(full), words);
    nf = strlen(full);
    if (!np || !nf)
        return 0;
    if (!strcmp(p, full))
        return 1;
    if (np < 3 || !strcmp(p, "FRANCE") || !strcmp(p, "RADIO") || !same_digits(p, full))
        return 0;
    if (nf >= 3 && strstr(p, full))
        return 1;
    for (w = words; *w;) {
        size_t len = strcspn(w, " ");
        char tail[ST_LABEL];
        if (len == np && !strncmp(w, p, np))
            return 1; /* un mot entier du nom */
        /* Un nom qui tient dans les 8 caractères n'a pas besoin d'être abrégé : « RCF »
         * n'est pas « RCFM ». */
        st_norm(tail, sizeof(tail), w);
        if (cut && np >= 4 && abbreviates(p, tail))
            return 1;
        w += len;
        while (*w == ' ')
            w++;
    }
    return 0;
}

static int rds_match(const char *pattern, const char *p, int *is_prefix)
{
    size_t n = strlen(pattern);

    *is_prefix = n > 1 && pattern[n - 1] == '*';
    if (*is_prefix)
        return !strncmp(pattern, p, n - 1);
    return !strcmp(pattern, p);
}

/* Le logo a-t-il ce nom, par la liste ou appris ? Longueur du préfixe pour « ICI* », 100
 * pour un nom entier, 0 sinon. */
static int own_name(const struct st_logo *l, const char *p)
{
    int best = 0;

    for (int i = 0; i < l->nrds; i++) {
        int prefix;
        if (rds_match(l->rds[i], p, &prefix)) {
            int v = prefix ? (int)strlen(l->rds[i]) - 1 : 100;
            best = v > best ? v : best;
        }
    }
    for (int i = 0; i < l->nlearned; i++)
        if (!strcmp(l->learned[i], p))
            best = 100;
    return best;
}

/* Logo désigné par un nom reçu sur la fréquence k, -1 = inconnu. La station attendue sur
 * cette fréquence passe d'abord, avec les noms seulement ressemblants ; ailleurs, il faut
 * un nom de la liste ou appris. */
static int identify(const struct stations *s, int k, const char *ps)
{
    char p[ST_PS + 1];
    int base = s->by_slot[k], best = 0, who = -1;

    st_norm(p, sizeof(p), ps);
    if (!p[0])
        return -1;
    if (base >= 0 && (own_name(&s->logo[base], p) || st_compatible(s->logo[base].words, p)))
        return base;
    for (int i = 0; i < s->count; i++) {
        int v = own_name(&s->logo[i], p);
        if (v > best) {
            best = v;
            who = i;
        }
    }
    return who;
}

/* --------------------------------------------------- noms qui ne défilent pas */

static int is_fixed(const struct stations *s, const char *ps)
{
    char p[ST_PS + 1];

    st_norm(p, sizeof(p), ps);
    for (int i = 0; i < s->nfixed; i++)
        if (!strcmp(s->fixed[i], p))
            return 1;
    return 0;
}

static void add_fixed(struct stations *s, const char *p)
{
    if (!p[0] || is_fixed(s, p))
        return;
    if (s->nfixed == ST_MAX_FIXED) { /* plein : le plus ancien s'en va */
        memmove(s->fixed[0], s->fixed[1], sizeof(s->fixed[0]) * (ST_MAX_FIXED - 1));
        s->nfixed--;
    }
    snprintf(s->fixed[s->nfixed++], sizeof(s->fixed[0]), "%s", p);
    s->dirty = 1;
}

/* Un des noms connus pour ne pas défiler est-il celui de cette station ? */
static int logo_is_fixed(const struct stations *s, int i)
{
    int k = st_slot(s->logo[i].freq);

    for (int j = 0; k >= 0 && j < s->nfixed; j++)
        if (identify(s, k, s->fixed[j]) == i)
            return 1;
    return 0;
}

/* ----------------------------------------------------------------- liste */

void st_init(struct stations *s)
{
    memset(s, 0, sizeof(*s));
    memset(s->by_slot, -1, sizeof(s->by_slot));
    s->live.slot = -1;
    s->live.seen = -1;
}

int st_add(struct stations *s, const char *id, int freq, const char *label, const char *words)
{
    struct st_logo *l;
    int k = st_slot(freq);

    if (s->count == ST_MAX_LOGOS)
        return -1;
    l = &s->logo[s->count];
    memset(l, 0, sizeof(*l));
    snprintf(l->id, sizeof(l->id), "%s", id);
    snprintf(l->label, sizeof(l->label), "%s", label);
    snprintf(l->words, sizeof(l->words), "%s", words);
    l->freq = k >= 0 ? freq : 0;
    if (k >= 0 && s->by_slot[k] < 0)
        s->by_slot[k] = (int8_t)s->count;
    return s->count++;
}

void st_add_rds(struct stations *s, int i, const char *name)
{
    struct st_logo *l;
    char p[ST_PS + 1];
    size_t n = strlen(name);
    int prefix = n > 1 && name[n - 1] == '*';

    if (i < 0 || i >= s->count)
        return;
    l = &s->logo[i];
    st_norm(p, sizeof(p), name);
    if (!p[0] || l->nrds == ST_MAX_RDS)
        return;
    snprintf(l->rds[l->nrds++], sizeof(l->rds[0]), "%s%s", p, prefix ? "*" : "");
}

/* --------------------------------------------------------------- réception */

/* Retient un nom pour une fréquence. Renvoie 1 : la confirmation d'une station a pu changer
 * aussi une autre touche. */
static int retain(struct stations *s, int k, const char *ps, int logo)
{
    int before = s->ps[k][0] ? identify(s, k, s->ps[k]) : -2; /* -2 : aucun nom jusqu'ici */

    if (logo >= 0 && !s->logo[logo].confirmed) {
        s->logo[logo].confirmed = 1;
        s->dirty = 1;
    }
    snprintf(s->ps[k], sizeof(s->ps[k]), "%s", ps);
    /* Un autre nom de la même station n'apporte rien à enregistrer. */
    if (before != logo && (logo >= 0 || s->by_slot[k] >= 0))
        s->dirty = 1;
    return 1;
}

int st_current(struct stations *s, int freq, const uint8_t *raw, long now)
{
    char ps[ST_PS + 1];
    int k = st_slot(freq), base, who, shown;

    if (k != s->live.slot) {
        memset(&s->live, 0, sizeof(s->live));
        s->live.slot = k;
        s->live.seen = -1;
        s->live.since = now;
    }
    if (k < 0)
        return 0;
    ps_text(ps, raw);
    if (!ps[0] || !strcmp(ps, s->live.ps))
        return 0;
    snprintf(s->live.ps, sizeof(s->live.ps), "%s", ps);
    s->live.since = now;
    s->live.settled = 0;
    snprintf(s->heard[k], sizeof(s->heard[k]), "%s", ps);
    who = identify(s, k, ps);
    base = s->by_slot[k];
    shown = st_logo_of(s, freq);
    if (s->live.seen < 0) {
        if (who >= 0 && (base < 0 || who == base))
            s->live.seen = who;
    } else if (who != s->live.seen) {
        s->live.other = 1;
    } else if (s->live.other) {
        /* nom de la station, autre chose, puis de nouveau son nom : il défile */
        s->live.other = 0;
        if (!s->logo[who].varies) {
            s->logo[who].varies = 1;
            s->dirty = 1;
        }
    }
    if (shown >= 0 && who != shown && (who < 0 || who != base))
        return 0; /* contredit le logo affiché : st_tick décidera */
    return retain(s, k, ps, who);
}

int st_tick(struct stations *s, long now)
{
    char p[ST_PS + 1];
    int k = s->live.slot, base, who;

    if (k < 0 || !s->live.ps[0] || s->live.settled || now - s->live.since < ST_FIXED_S)
        return 0;
    s->live.settled = 1;
    st_norm(p, sizeof(p), s->live.ps);
    if (!p[0])
        return 0;
    add_fixed(s, p);
    who = identify(s, k, s->live.ps);
    base = s->by_slot[k];
    if (who >= 0 && who == base) {
        /* Nom reconnu seulement par ressemblance : il servira aussi sur les autres
         * fréquences, sauf s'il pourrait être celui d'une autre station de la liste. */
        struct st_logo *l = &s->logo[who];
        int alone = 1;
        for (int i = 0; i < s->count; i++)
            if (i != who && strcmp(s->logo[i].words, l->words) &&
                (own_name(&s->logo[i], p) || st_compatible(s->logo[i].words, p)))
                alone = 0;
        if (alone && !own_name(l, p) && l->nlearned < ST_MAX_LEARNED) {
            snprintf(l->learned[l->nlearned++], sizeof(l->learned[0]), "%s", p);
            s->dirty = 1;
        }
        return 0;
    }
    /* Nom inconnu sur une fréquence de la liste : une autre station, sauf si celle de la
     * liste n'a jamais été reconnue (son nom RDS est peut-être celui-là) ou si son nom
     * défile. */
    if (who < 0 && base >= 0 && (!s->logo[base].confirmed || s->logo[base].varies))
        return 0;
    return retain(s, k, s->live.ps, who);
}

int st_listed(struct stations *s, int freq, const uint8_t *raw)
{
    char ps[ST_PS + 1];
    int k = st_slot(freq), shown, who;

    if (k < 0)
        return 0;
    ps_text(ps, raw);
    if (!ps[0] || (k == s->live.slot && s->live.ps[0])) /* la station écoutée fait foi */
        return 0;
    snprintf(s->heard[k], sizeof(s->heard[k]), "%s", ps);
    if (!strcmp(ps, s->ps[k]))
        return 0;
    who = identify(s, k, ps);
    shown = st_logo_of(s, freq);
    if (shown >= 0 && who != shown && (who < 0 || who != s->by_slot[k])) {
        /* Nom relevé une seule fois : il ne contredit le logo affiché que si l'on sait que
         * l'un des deux noms ne défile pas. */
        if (s->logo[shown].varies)
            return 0;
        if (who < 0 && !(s->logo[shown].confirmed && (is_fixed(s, ps) || logo_is_fixed(s, shown))))
            return 0;
    }
    return retain(s, k, ps, who);
}

int st_logo_of(const struct stations *s, int freq)
{
    int k = st_slot(freq), base, who;

    if (k < 0)
        return -1;
    base = s->by_slot[k];
    if (!s->ps[k][0])
        return base;
    who = identify(s, k, s->ps[k]);
    if (who >= 0 || base < 0)
        return who;
    return s->logo[base].confirmed && !s->logo[base].varies ? -1 : base;
}

/* ----------------------------------------------------------- enregistrement */

struct out {
    char *p;
    size_t n, len;
};

static void put(struct out *o, const char *line)
{
    size_t l = strlen(line);

    if (o->len + l < o->n) { /* une ligne entière ou rien */
        memcpy(o->p + o->len, line, l + 1);
        o->len += l;
    }
}

size_t st_save(const struct stations *s, char *buf, size_t n)
{
    struct out o = {buf, n, 0};
    char line[96];

    if (!n)
        return 0;
    buf[0] = 0;
    for (int i = 0; i < s->count; i++) {
        const struct st_logo *l = &s->logo[i];
        if (!l->confirmed && !l->varies && !l->nlearned)
            continue;
        snprintf(line, sizeof(line), "station %s %d %d %s\n", l->id, l->confirmed, l->varies, l->label);
        put(&o, line);
        for (int j = 0; j < l->nlearned; j++) {
            snprintf(line, sizeof(line), "nom %s %s\n", l->id, l->learned[j]);
            put(&o, line);
        }
    }
    for (int i = 0; i < s->nfixed; i++) {
        snprintf(line, sizeof(line), "fixe %s\n", s->fixed[i]);
        put(&o, line);
    }
    for (int k = 0; k < ST_SLOTS; k++) {
        if (!s->ps[k][0] || (s->by_slot[k] < 0 && identify(s, k, s->ps[k]) < 0))
            continue;
        snprintf(line, sizeof(line), "recu %d %s\n", slot_freq(k), s->ps[k]);
        put(&o, line);
    }
    return o.len;
}

static int find_id(const struct stations *s, const char *id)
{
    for (int i = 0; i < s->count; i++)
        if (!strcmp(s->logo[i].id, id))
            return i;
    return -1;
}

void st_load(struct stations *s, char *text)
{
    char *line, *save = NULL;
    int cur = -1; /* station de la dernière ligne « station », si elle est toujours là */

    for (line = strtok_r(text, "\r\n", &save); line; line = strtok_r(NULL, "\r\n", &save)) {
        char id[ST_ID], word[16], p[ST_PS + 1];
        int a, b, off = 0;
        if (sscanf(line, "station %7s %d %d %n", id, &a, &b, &off) == 3 && off) {
            cur = find_id(s, id);
            if (cur >= 0 && strcmp(s->logo[cur].label, line + off))
                cur = -1; /* cette place de la liste est à une autre station */
            if (cur >= 0) {
                s->logo[cur].confirmed = a == 1;
                s->logo[cur].varies = b == 1;
            }
        } else if (sscanf(line, "nom %7s %15s", id, word) == 2) {
            st_norm(p, sizeof(p), word);
            if (cur >= 0 && !strcmp(s->logo[cur].id, id) && p[0] && !own_name(&s->logo[cur], p) &&
                st_compatible(s->logo[cur].words, p) && s->logo[cur].nlearned < ST_MAX_LEARNED)
                snprintf(s->logo[cur].learned[s->logo[cur].nlearned++], sizeof(p), "%s", p);
        } else if (sscanf(line, "fixe %15s", word) == 1) {
            st_norm(p, sizeof(p), word);
            add_fixed(s, p);
        } else if (sscanf(line, "recu %d %n", &a, &off) == 1 && off && line[off]) {
            int k = st_slot(a);
            if (k >= 0)
                snprintf(s->ps[k], sizeof(s->ps[k]), "%.8s", line + off);
        }
    }
    s->dirty = 0;
}
