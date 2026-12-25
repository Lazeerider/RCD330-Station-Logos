/* Tests du mode station (stations.c) sur l'ordinateur, sans autoradio ni émulation.
 *
 * Compilation et exécution : test/tester_stations.sh
 * Chaque scénario part d'une liste de stations françaises et rejoue les messages du tuner :
 * station écoutée (0x3d) et liste FM (0x40), avec une horloge simulée.
 */
#include "../stations.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int ok, ko;

static void verifier(const char *texte, int condition)
{
    if (condition)
        ok++;
    else {
        ko++;
        printf("  ÉCHEC  %s\n", texte);
    }
}

/* ---------------------------------------------------------- scénarios */

static struct stations s;
static long t; /* horloge simulée, en secondes */

enum { RMC, INTER, CHERIE, RTL2, NOSTALGIE, CULTURE, RIRE, JAZZ, RCFM, FINFO, NRJ, SKY, RFM, FUN, MUSIQUE, AZUR };

static void liste(void)
{
    static const struct { const char *id; int f; const char *label, *words, *rds; } l[] = {
        {"10430", 10430, "RMC", "RMC", "RMC"},
        {"9590", 9590, "France Inter", "FRANCE INTER", NULL},
        {"9270", 9270, "Chérie FM", "CHERIE FM", "CHERIEFM"},
        {"9640", 9640, "RTL2", "RTL2", "RTL2"},
        {"9140", 9140, "Nostalgie", "NOSTALGIE", NULL},
        {"8920", 8920, "France Culture", "FRANCE CULTURE", NULL},
        {"10610", 10610, "Rire et Chansons", "RIRE ET CHANSONS", NULL},
        {"8870", 8870, "Jazz Radio", "JAZZ RADIO", NULL},
        {"8820", 8820, "RCFM", "RCFM", "RCFM"},
        {"10550", 10550, "France Info", "FRANCE INFO", NULL},
        {"10080", 10080, "NRJ", "NRJ", "NRJ"},
        {"8970", 8970, "Skyrock", "SKYROCK", "SKYROCK"},
        {"9850", 9850, "RFM", "RFM", "RFM"},
        {"9940", 9940, "Fun Radio", "FUN RADIO", "FUNRADIO"},
        {"9390", 9390, "France Musique", "FRANCE MUSIQUE", NULL},
        {"s16", 0, "ici Azur", "ICI AZUR", "ICI*"},
    };
    st_init(&s);
    t = 1000;
    for (size_t i = 0; i < sizeof(l) / sizeof(l[0]); i++) {
        int n = st_add(&s, l[i].id, l[i].f, l[i].label, l[i].words);
        if (l[i].rds)
            st_add_rds(&s, n, l[i].rds);
    }
}

static const uint8_t *ps8(const char *txt)
{
    static uint8_t b[ST_PS + 1];
    snprintf((char *)b, sizeof(b), "%-8.8s", txt);
    return b;
}

static void ecouter(int f, const char *nom) { st_current(&s, f, ps8(nom), t); }
static void relever(int f, const char *nom) { st_listed(&s, f, ps8(nom)); }
static void attendre(int secondes)
{
    for (int i = 0; i < secondes; i += 2) {
        t += 2;
        st_tick(&s, t);
    }
}
static int logo(int f) { return st_logo_of(&s, f); }

/* Enregistre, recharge dans une liste neuve : ce que fait un redémarrage. */
static void redemarrer(void)
{
    static char b[16384];
    st_save(&s, b, sizeof(b));
    liste();
    st_load(&s, b);
}

static void test_noms(void)
{
    static const struct { const char *mots, *ps; int attendu; } v[] = {
        {"RMC", "RMC", 1},              {"RMC", "RMC SPOR", 1},
        {"RMC", "NRJ", 0},              {"CHERIE FM", "CHERIE", 1},
        {"CHERIE FM", "CHERIEFM", 1},   {"FRANCE INTER", "INTER", 1},
        {"FRANCE INTER", "F INTER", 1}, {"FRANCE INTER", "FRINTER", 1},
        {"FRANCE INTER", "FRANCE I", 1},{"FRANCE INTER", "FRANCE", 0},
        {"FRANCE INFO", "FR INFO", 1},  {"FRANCE INFO", "INFO", 1},
        {"FRANCE INFO", "INTER", 0},    {"FRANCE CULTURE", "CULTURE", 1},
        {"NOSTALGIE", "NOSTALGI", 1},   {"RIRE ET CHANSONS", "CHANSONS", 1},
        {"RIRE ET CHANSONS", "RIRE", 1},{"RIRE ET CHANSONS", "ET", 0},
        {"JAZZ RADIO", "JAZZ", 1},      {"JAZZ RADIO", "JAZZRADI", 1},
        {"JAZZ RADIO", "RADIO", 0},     {"FUN RADIO", "FUN", 1},
        {"FUN RADIO", "FUN RADI", 1},   {"CHERIE FM", "CHERIE F", 1},
        {"RCFM", "ICI RCFM", 1},        {"RCFM", "RCF", 0},
        {"RTL2", "RTL 2", 1},           {"RTL2", "RTL", 0},
        {"RTL", "RTL2", 0},             {"EUROPE 1", "EUROPE 2", 0},
        {"EUROPE 1", "EUROPE1", 1},     {"EUROPE 1", "EUROPE", 0},
        {"SKYROCK", "SKYROCK", 1},      {"SKYROCK", "SKY", 0},
        {"RFM", "FRANCE M", 0},         {"100 RADIO", "100%RADI", 1},
        {"", "RMC", 0},                 {"RMC", "", 0},
    };
    char p[ST_PS + 1], texte[96];
    for (size_t i = 0; i < sizeof(v) / sizeof(v[0]); i++) {
        st_norm(p, sizeof(p), v[i].ps);
        snprintf(texte, sizeof(texte), "nom « %s » pour « %s » : %s", v[i].ps, v[i].mots,
                 v[i].attendu ? "accepté" : "refusé");
        verifier(texte, st_compatible(v[i].mots, p) == v[i].attendu);
    }
}

static void test_secours(void)
{
    liste();
    verifier("aucun nom reçu : logo de la fréquence", logo(10430) == RMC && logo(9640) == RTL2);
    verifier("fréquence hors liste, aucun nom : pas de logo", logo(10000) == -1);
    verifier("fréquence hors bande ou hors pas : pas de logo", logo(0) == -1 && logo(10432) == -1 && logo(20000) == -1);
    ecouter(10430, "");
    ecouter(10430, "        ");
    verifier("nom vide : logo de la fréquence", logo(10430) == RMC);
}

static void test_region(void)
{
    /* chez soi : les noms confirment la liste */
    liste();
    ecouter(10430, "RMC");
    attendre(40);
    ecouter(9640, "RTL 2");
    attendre(40);
    relever(9590, "INTER");
    verifier("noms reçus chez soi : logos inchangés", logo(10430) == RMC && logo(9640) == RTL2 && logo(9590) == INTER);
    relever(9640, "ALOUETTE");
    verifier("station écoutée : la liste ne la contredit pas", logo(9640) == RTL2);
    /* autre région : la liste FM est rafraîchie */
    ecouter(8750, "");
    relever(9870, "RMC");
    relever(10430, "NRJ");
    relever(9640, "ALOUETTE");
    verifier("station connue sur une autre fréquence : son logo", logo(9870) == RMC);
    verifier("autre station connue sur une fréquence de la liste : son logo", logo(10430) == NRJ);
    verifier("station inconnue sur une fréquence de la liste : pas de logo", logo(9640) == -1);
    verifier("fréquence sans nouvelle : logo de la liste", logo(9940) == FUN);
    redemarrer();
    verifier("après redémarrage : tout est retenu",
             logo(9870) == RMC && logo(10430) == NRJ && logo(9640) == -1 && logo(9590) == INTER);
    /* retour */
    ecouter(10430, "RMC");
    relever(9640, "RTL2");
    verifier("de retour : logos de la liste, sans attendre", logo(10430) == RMC && logo(9640) == RTL2);
}

static void test_ecoute_ailleurs(void)
{
    liste();
    ecouter(10430, "RMC");
    attendre(4);
    ecouter(9640, "RTL2");
    ecouter(10430, "ALOUETTE");
    verifier("nom inconnu à l'écoute : logo gardé au début", logo(10430) == RMC);
    attendre(28);
    verifier("toujours gardé avant 30 s", logo(10430) == RMC);
    attendre(4);
    verifier("retiré après 30 s sans changement", logo(10430) == -1);
    ecouter(9640, "NRJ");
    attendre(10);
    verifier("autre station connue : attend aussi 30 s", logo(9640) == RTL2);
    attendre(24);
    verifier("puis montre son logo", logo(9640) == NRJ);
    ecouter(9850, "CHERIEFM");
    ecouter(10000, "CHERIEFM");
    verifier("fréquence hors liste : logo immédiat", logo(10000) == CHERIE);
}

static void test_nom_sans_rapport(void)
{
    /* La station de la liste a un nom RDS qui n'a rien à voir : elle garde son logo. */
    liste();
    ecouter(8870, "SWING FM");
    attendre(120);
    relever(8870, "SWING FM");
    verifier("station jamais reconnue par son nom : logo de la fréquence gardé", logo(8870) == JAZZ);
    redemarrer();
    verifier("de même après redémarrage", logo(8870) == JAZZ);
}

static void test_nom_defilant(void)
{
    static const char *const defile[] = {"RMC", "INFO", "TALK", "SPORT", "RMC", "BOURDIN", "DIRECT", "RMC"};
    int garde = 1;
    liste();
    ecouter(10550, "INFO");
    attendre(40); /* « INFO » est le nom fixe de France Info */
    verifier("mot du nom sur sa fréquence : reconnu", logo(10550) == FINFO);
    relever(10700, "INFO");
    verifier("nom appris, reconnu sur une autre fréquence", logo(10700) == FINFO);
    for (int tour = 0; tour < 5; tour++)
        for (size_t i = 0; i < sizeof(defile) / sizeof(defile[0]); i++) {
            ecouter(10430, defile[i]);
            attendre(6);
            garde &= logo(10430) == RMC;
        }
    verifier("nom qui défile : le logo ne bouge jamais", garde);
    ecouter(10430, "BOURDIN");
    attendre(600);
    verifier("texte resté longtemps sur une station au nom défilant : logo gardé", logo(10430) == RMC);
    relever(10430, "SPORT");
    ecouter(9590, "INTER");
    relever(10430, "INFO");
    verifier("relevé de la liste au milieu du défilement : ignoré", logo(10430) == RMC);
    redemarrer();
    relever(10430, "TALK");
    verifier("défilement retenu après redémarrage", logo(10430) == RMC);
    /* station au nom défilant, ailleurs : fréquence hors liste */
    garde = 1;
    ecouter(9870, "RMC");
    for (size_t i = 1; i < sizeof(defile) / sizeof(defile[0]); i++) {
        ecouter(9870, defile[i]);
        attendre(6);
        garde &= logo(9870) == RMC;
    }
    verifier("même station sur une fréquence hors liste : logo stable", garde);
}

static void test_apprentissage(void)
{
    liste();
    ecouter(9590, "INTER");
    attendre(10);
    relever(8780, "INTER");
    verifier("nom pas encore appris : pas de logo ailleurs", logo(8780) == -1);
    attendre(22);
    verifier("nom appris après 30 s : logo ailleurs", logo(8780) == INTER);
    redemarrer();
    verifier("nom appris conservé après redémarrage", logo(8780) == INTER);
    ecouter(9140, "NOSTALGI");
    attendre(40);
    relever(10100, "NOSTALGI");
    verifier("nom coupé à 8 caractères : appris", logo(10100) == NOSTALGIE);
    ecouter(10550, "FRANCE I");
    attendre(40);
    relever(10020, "FRANCE I");
    verifier("nom ambigu entre deux stations de la liste : non appris",
             logo(10550) == FINFO && logo(10020) == -1);
    ecouter(8920, "FRANCE");
    attendre(40);
    relever(10010, "FRANCE");
    verifier("mot trop général : non appris", logo(8920) == CULTURE && logo(10010) == -1);
    relever(10030, "ICI PROV");
    relever(10040, "ICI AZUR");
    verifier("« ICI* » de la liste : toutes les variantes régionales", logo(10030) == AZUR && logo(10040) == AZUR);
    relever(8820, "ICI RCFM");
    verifier("le nom de la fréquence passe avant « ICI* »", logo(8820) == RCFM);
}

static void test_liste_seule(void)
{
    /* Noms relevés sans jamais écouter : on ne retire rien sans preuve. */
    liste();
    relever(10430, "RMC");
    relever(10430, "XYZ");
    verifier("relevé contradictoire, aucun nom connu pour ne pas défiler : logo gardé", logo(10430) == RMC);
    ecouter(9000, "XYZ");
    attendre(40);
    ecouter(9640, "RTL2");
    relever(10430, "XYZ ");
    verifier("même relevé, nom connu pour ne pas défiler : pas de logo", logo(10430) == -1);
    ecouter(10430, "");
    relever(10430, "RMC");
    verifier("station écoutée sans nom : la liste compte encore", logo(10430) == RMC);
    ecouter(10430, "RMC");
    relever(10430, "NRJ");
    verifier("station écoutée avec un nom : elle fait foi", logo(10430) == RMC);
}

static void test_donnees_hostiles(void)
{
    static char grand[65536], b[400];
    uint8_t brut[ST_PS] = {0xff, 0x80, 'R', 'M', 'C', 0, 7, 0x7f};
    unsigned x = 12345;

    liste();
    st_current(&s, 10430, brut, t);
    verifier("octets hors ASCII ignorés", !strcmp(s.heard[st_slot(10430)], "RMC"));
    for (int i = 0; i < 200000; i++) { /* messages au hasard : ni plantage ni rang invalide */
        x = x * 1103515245u + 12345u;
        for (int j = 0; j < ST_PS; j++)
            brut[j] = (uint8_t)((x >> (j % 4 * 8)) & 0x5f);
        t += x % 7;
        if (x & 0x10000)
            st_current(&s, (int)(x % 12000), brut, t);
        else
            st_listed(&s, 8750 + (int)(x % 400) * 5, brut);
        st_tick(&s, t);
        int l = logo((int)(x % 12000));
        if (l < -1 || l >= s.count) {
            verifier("rang de logo valide", 0);
            return;
        }
    }
    verifier("200 000 messages au hasard", 1);
    size_t n = st_save(&s, b, sizeof(b));
    verifier("enregistrement borné, lignes entières", n < sizeof(b) && strlen(b) == n && b[n - 1] == '\n');
    st_save(&s, grand, sizeof(grand));
    liste();
    st_load(&s, grand);
    for (size_t i = 0; i < sizeof(grand) - 1; i++) {
        x = x * 1103515245u + 12345u;
        grand[i] = (char)(32 + (x >> 16) % 96);
        if ((x >> 8) % 23 == 0)
            grand[i] = '\n';
    }
    memcpy(grand, "station 10430 9 -4 RMC\nnom 10430 ABCDEFGHIJKLMNOPQRST\nrecu 99999 X\nrecu\nfixe\nnom\nstation\n", 92);
    st_load(&s, grand);
    verifier("fichier abîmé : relu sans dommage", logo(10430) >= -1);
    liste();
    for (int i = 0; i < 100; i++)
        st_add(&s, "s99", 8750 + i * 10, "Radio", "RADIO");
    verifier("liste pleine : 40 stations au plus", s.count == ST_MAX_LOGOS);
}

static void test_autre_liste(void)
{
    static char b[16384];
    liste();
    ecouter(9590, "INTER");
    attendre(40);
    ecouter(10430, "RMC");
    attendre(40);
    st_save(&s, b, sizeof(b));
    verifier("enregistrement lisible", strstr(b, "station 9590 1 0 France Inter\nnom 9590 INTER\n") != NULL);
    st_init(&s);
    st_add(&s, "9590", 9590, "Radio Test", "RADIO TEST");
    st_add(&s, "10430", 10430, "RMC", "RMC");
    st_load(&s, b);
    verifier("autre station à la même place : rien de l'ancienne", !s.logo[0].confirmed && !s.logo[0].nlearned);
    verifier("station inchangée : ce qui a été appris reste", s.logo[1].confirmed == 1);
    verifier("nom reçu qui n'est plus celui de la liste : logo de la fréquence", logo(9590) == 0);
    verifier("rien à enregistrer après lecture", !s.dirty);
}

static void test_ecritures(void)
{
    /* Un trajet ordinaire ne doit pas user la mémoire flash. */
    int ecrits = 0;
    liste();
    ecouter(10430, "RMC");
    attendre(40);
    s.dirty = 0;
    for (int i = 0; i < 500; i++) {
        ecouter(10430, "RMC");
        ecouter(10430, i % 2 ? "INFO" : "RMC");
        relever(9590, "INTER");
        attendre(4);
        ecrits += s.dirty;
        s.dirty = 0;
    }
    verifier("mêmes stations pendant une heure : 3 écritures au plus", ecrits <= 3);
    /* nom qui alterne entre deux formes de la même station */
    ecouter(9270, "CHERIEFM");
    attendre(40);
    s.dirty = 0;
    ecrits = 0;
    for (int i = 0; i < 500; i++) {
        ecouter(9270, i % 2 ? "CHERIE" : "CHERIEFM");
        attendre(4);
        ecrits += s.dirty;
        s.dirty = 0;
    }
    verifier("deux formes du nom de la même station : 1 écriture au plus", ecrits <= 1);
}

int main(void)
{
    test_noms();
    test_secours();
    test_region();
    test_ecoute_ailleurs();
    test_nom_sans_rapport();
    test_nom_defilant();
    test_apprentissage();
    test_liste_seule();
    test_autre_liste();
    test_ecritures();
    test_donnees_hostiles();
    printf("%d vérification(s) réussie(s), %d échec(s)\n", ok, ko);
    return ko != 0;
}
