/*
 * stations — quel logo montrer sur une fréquence FM, d'après le nom RDS reçu.
 *
 * Module sans entrée-sortie ni dépendance au HMI : librcdlogo.c lui donne les noms reçus
 * du tuner et lui demande le logo d'une fréquence. Il se teste donc aussi sur l'ordinateur
 * (test/tester_stations.c).
 *
 * Pourquoi le nom RDS (PS, 8 caractères) et pas le code PI : le microcontrôleur de la radio
 * décode le PI mais ne le transmet jamais au HMI (RAPPORT_ANALYSE.md, partie 12). Le nom et
 * la fréquence sont les deux seules identités qui arrivent.
 *
 * Règles, pour une fréquence F et le nom P reçu dessus :
 *  1. aucun nom reçu : logo de la fréquence dans la liste (secours) ;
 *  2. P est le nom d'une station de la liste : son logo, quelle que soit la fréquence ;
 *  3. P est inconnu : aucun logo si la station attendue sur F a déjà été reconnue par son
 *     nom (c'est donc une autre station : changement de région), sinon logo de la fréquence.
 *
 * Certaines stations font défiler du texte dans leur nom. Un nom qui contredit la liste
 * n'est donc retenu, sur la station écoutée, qu'après ST_FIXED_S secondes sans changement,
 * et une station dont le nom défile n'est jamais effacée par un nom inconnu.
 *
 * Aucune fonction n'est réentrante sur une même structure : l'appelant tient un verrou.
 */
#ifndef STATIONS_H
#define STATIONS_H

#include <stddef.h>
#include <stdint.h>

#define ST_F_MIN 6500  /* 65,00 MHz, en unités de 10 kHz */
#define ST_F_MAX 10800 /* 108,00 MHz */
#define ST_F_STEP 5    /* pas de 50 kHz */
#define ST_SLOTS ((ST_F_MAX - ST_F_MIN) / ST_F_STEP + 1)

#define ST_MAX_LOGOS 40  /* stations par liste */
#define ST_PS 8          /* longueur d'un nom RDS */
#define ST_MAX_RDS 8     /* noms RDS donnés par la liste, par station */
#define ST_MAX_LEARNED 4 /* noms appris à l'écoute, par station */
#define ST_MAX_FIXED 64  /* noms connus pour ne pas défiler */
#define ST_FIXED_S 30    /* un nom inchangé pendant 30 s d'écoute ne défile pas */
#define ST_ID 8
#define ST_LABEL 40

struct st_logo {
    char id[ST_ID];                      /* « 10430 » (fréquence) ou « s07 » (sans fréquence) */
    char label[ST_LABEL];                /* nom de la station dans la liste */
    char words[ST_LABEL];                /* ses mots, sans accents : « FRANCE INTER » */
    int freq;                            /* fréquence de la liste, 0 = aucune */
    char rds[ST_MAX_RDS][ST_PS + 2];     /* noms RDS de la liste ; « ICI* » : commence par ICI */
    int nrds;
    char learned[ST_MAX_LEARNED][ST_PS + 1];
    int nlearned;
    uint8_t confirmed;                   /* un de ses noms a déjà été reçu */
    uint8_t varies;                      /* son nom défile */
};

struct stations {
    struct st_logo logo[ST_MAX_LOGOS];
    int count;
    int8_t by_slot[ST_SLOTS];            /* logo de chaque fréquence de la liste, -1 = aucun */
    char ps[ST_SLOTS][ST_PS + 1];        /* nom retenu par fréquence, "" = aucun */
    char heard[ST_SLOTS][ST_PS + 1];     /* dernier nom entendu (compte rendu seulement) */
    char fixed[ST_MAX_FIXED][ST_PS + 1]; /* noms qui ne défilent pas, forme comparable */
    int nfixed;
    int dirty;                           /* quelque chose à enregistrer */
    struct {                             /* station écoutée */
        int slot;                        /* -1 = aucune, ou AM */
        char ps[ST_PS + 1];
        long since;                      /* arrivée de ce nom, en secondes */
        int seen;                        /* logo reconnu pendant cette écoute, -1 = aucun */
        uint8_t other;                   /* un autre nom est passé depuis */
        uint8_t settled;                 /* les ST_FIXED_S secondes sont écoulées et traitées */
    } live;
};

int st_slot(int freq); /* rang d'une fréquence, -1 si hors bande FM ou hors pas */

/* Liste des stations. st_add renvoie le rang du logo, -1 si la liste est pleine. */
void st_init(struct stations *s);
int st_add(struct stations *s, const char *id, int freq, const char *label, const char *words);
void st_add_rds(struct stations *s, int logo, const char *name);

/* Ce que dit le tuner. Renvoie 1 si le logo d'une fréquence a pu changer. ps : 8 octets
 * tels que reçus. now : horloge monotone, en secondes. */
int st_current(struct stations *s, int freq, const uint8_t *ps, long now);
int st_listed(struct stations *s, int freq, const uint8_t *ps);
int st_tick(struct stations *s, long now);

/* Logo à montrer sur une fréquence, -1 = aucun. */
int st_logo_of(const struct stations *s, int freq);

/* Ce qui a été appris, en texte, pour /pss2 (longueur écrite) ; st_load le relit et ignore
 * ce qui ne correspond plus à la liste. st_load modifie le texte. */
size_t st_save(const struct stations *s, char *out, size_t n);
void st_load(struct stations *s, char *text);

/* Exposées pour les tests. */
void st_norm(char *out, size_t n, const char *in);
int st_compatible(const char *words, const char *ps_norm);

#endif
