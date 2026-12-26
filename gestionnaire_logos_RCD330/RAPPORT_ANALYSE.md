# Rapport d'analyse : gestionnaire de logos FM pour RCD330 (logiciel FR 5614)

26 décembre 2026, version 2.0. Firmware analysé :
`std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar`, dont le programme d'écran est `/opt/hmi`
(9 871 535 octets, MD5 `e42c2c8a96603b5d853a73791b263f2f`).

**Statut.**

- **La version 1.0 fonctionne sur l'autoradio**, d'après son propriétaire (23 décembre 2026) :
  la sonde a validé la méthode d'affichage, et les logos par fréquence s'affichent.
- **La version 2.0 est installée sur ce même autoradio** (compte rendu et `resultat.txt` relevés le
  26 décembre 2026, partie 10). Elle garde la méthode d'affichage et y ajoute un paquet
  d'installation unique, qui fait lui-même les contrôles (7.5), et un mode où le logo suit le nom
  RDS de la station (partie 12). Les deux fonctionnent. L'essai a aussi montré un défaut du mode
  station : un nom RDS mal reçu peut effacer le logo d'une station (12.4).
- **Les tests de la partie 9 restent hors de l'autoradio** : ils exécutent le vrai `/opt/hmi`, les
  vraies bibliothèques et le vrai chargeur du firmware sous émulation ARM, mais sans écran, GPU,
  tuner ni bus CAN.
- **Le code PI n'est pas utilisable** : le microcontrôleur de la radio le décode mais ne le
  transmet jamais au programme de l'écran, et il ne lit pas l'ECC (partie 12). Le mode évolué
  s'appuie donc sur le nom RDS, avec la fréquence en secours.

## 1. Résumé

L'objectif est d'afficher un logo par station FM sur les 15 touches de présélection, comme
le MIB (firmware `MSTD_EU_VW_P5301 MU0486`, pris comme référence visuelle).

La solution retenue ne modifie aucun fichier du firmware, sauf `/opt/hmi`, remplacé par un
lanceur de moins de 2 Ko :

- **le programme d'origine reste intact** : il est conservé sous `/opt/rcdlogo/hmi` par un
  lien physique, donc le même fichier, sans place supplémentaire ;
- **la bibliothèque** `librcdlogo.so` (49 Ko) est chargée dans le HMI par `LD_PRELOAD`. Elle
  vérifie d'abord qu'il s'agit exactement du binaire analysé. Elle remplace ensuite deux
  entrées de vtable pour connaître la fréquence affichée sur chaque touche, et redirige les
  enregistrements d'image de la touche vers un fichier « fond + logo » préparé sur le PC ;
- **deux modes**, choisis par le jeu de logos et changés par une clé, sans mise à jour :
  *fréquence* (celui de la version 1.0, par défaut) et *station*, où une troisième entrée de
  vtable donne le nom RDS reçu sur chaque fréquence (partie 12) ;
- **les logos** sont composés sur l'ordinateur (`rcdlogo.py`), au format d'image natif du
  HMI. Ils sont importés depuis une clé USB ou une carte SD, et stockés dans `/pss2/rcdlogo`.
  L'outil tourne sous macOS, Windows et Linux, avec Python 3.8 ou plus récent ;
- **les stations** viennent de l'utilisateur, où qu'il soit : chaque image porte la fréquence
  affichée sur la touche, puis le nom de la station (`98.0 Ma radio.png`), sur toute la bande FM
  mondiale, de 65 à 108 MHz. Une liste (RTF de TextEdit, texte ou CSV) peut la remplacer. Rien
  n'est propre à une région ni à un pays dans la bibliothèque, l'outil et les paquets de la
  commande `paquets` ;
- **l'installation** tient en un seul paquet de mise à jour au format de sysupdate. Il contrôle
  d'abord l'autoradio (version du HMI, variante, place, fichiers, bibliothèque) et n'installe
  que si tout est bon : sinon il s'arrête sans rien modifier et écrit pourquoi sur la clé. Une
  commande de l'outil PC prépare toute la clé ;
- **le retour en arrière** passe par un paquet de désinstallation, et réinstaller le firmware
  d'origine reste possible à tout moment, avec VariantConflictByPass d'abord, comme la première
  fois. Les paquets portent une version (`AP_VER` 0.1.0.0) que sysupdate accepte toujours, et
  remettent ensuite le `stdplus.ini` de l'autoradio.

Le « gestionnaire de logos » demandé n'est pas une page de l'écran de l'autoradio, mais
l'outil PC et le dossier `RCDLOGO` de la clé. Les raisons sont en 7.2.

## 2. Matière analysée et méthode

- **Firmware RCD330** : le `.tar` d'origine, extrait proprement. Le dossier extrait du Bureau
  contient des fichiers « XSym » de macOS à la place des liens symboliques : il n'a servi à
  rien.
- **Binaires désassemblés** :
  - `/opt/hmi` (programme d'écran) ;
  - `/opt/sysupdate` (mises à jour) ;
  - `/opt/pwr_agent` (lancement des processus) ;
  - `vipImage.bin`, le programme du microcontrôleur Renesas RH850 qui pilote le tuner
    (partie 12) ;
  - scripts `rcS` et `launch.sh`.
- **Outils** : scripts Python écrits pour l'occasion (dossier `analyse/`).
  - `armdb.py` : désassemblage complet avec capstone, PLT, références aux chaînes, appels.
  - `rtti.py` : classes C++ retrouvées par leur RTTI.
  - `hdis.py` : affichage et recherche.
  - `ovg.py` : format d'image.
  - `vip.py` : désassemblage et références du microcontrôleur, avec les tables RH850 de GNU
    binutils.

  Le décompilateur Ghidra n'a pas pu être lancé : l'analyse repose sur le désassemblage, les
  chaînes et les références.
- **Interface du MIB** (captures) : référence pour la disposition, avec le logo dans la
  partie haute de la touche. Le firmware MIB (5,1 Go, paquets signés par
  `metainfo2.txt`) relève d'une autre plateforme : il a été parcouru, mais rien n'en est
  repris.
- **Limite imposée par le binaire** : `/opt/hmi` est dépouillé de ses symboles. Les noms de
  classes viennent du RTTI. Les noms de fonctions de ce rapport sont déduits du code, par
  exemple « UpdatePresetsInfo » ou « chargeur d'images ». Le projet C++ d'origine n'a pas été
  reconstitué, et n'avait pas besoin de l'être.

## 3. Axe 1 : architecture

**Plateforme.**
- Processeur : i.MX6 (Cortex-A9).
- Système : Linux 3.0.38, glibc 2.13, image système LTIB de 2013.
- Shell des scripts : bash (`/bin/sh` y mène) ; les autres commandes viennent de
  busybox 1.20.2, d'après le diagnostic (7.6). La racine du système n'est pas dans le paquet de
  mise à jour : un autre autoradio pourrait avoir un autre shell.

**Démarrage** (`/etc/rc.d/rcS`, puis `/opt/launch.sh`) :

1. montage de `/pss1` et `/pss2` (UBIFS de 8 Mo chacun, `-o sync`). Si l'un ne monte pas,
   il est reformaté puis rempli à partir de l'autre ;
2. si `/sysupdate/flag.ini` contient `FLAG_UPDATE_HOST`, `FLAG_UPDATE_VIP` ou
   `FLAG_UPDATE_HOST_ERROR`, c'est le **mode mise à jour** : `/` est remonté en écriture et
   `sysupdate` démarre avec sa propre interface, sans HMI. Avec `FLAG_UPDATE_HOST_ERROR`,
   sysupdate et ses bibliothèques sont d'abord restaurés depuis `/sysupdate/backup` ;
3. sinon, `/` est remonté **en lecture seule** et `launch.sh` démarre `vmf`, `hal_init`,
   `pwr_agent`, `sysupdate` (en veille) et `mfid` ;
4. `pwr_agent` lance `./hmi > /dev/null 2>&1 &` depuis `/opt`, d'après sa table de processus
   en 0x1b6e0 (entrées de 24 octets : `./hmi &`, `./wifi &`, `./diag_eol &`). Le nom du
   processus n'est vérifié nulle part.

**Le programme `/opt/hmi`.**
- Format : ELF ARM EABI5 non relogeable (base 0x8000), compilé pour ARMv5T sans FPU, liaison
  paresseuse, pas de RELRO.
- Interface : Qt 4.7.4, avec QtCore seulement. Pas de QtGui : le rendu passe par OpenGL ES 2
  (Vivante) au travers d'un cadre maison, `STDPlusLogicalControlLibrary` (préfixe « Igdt »).
- Classes : 439 classes C++ portent un RTTI, dont 125 pages (`…Page`) et des contrôles
  (`IgdtButton`, `IgdtImageItem`, `IgdtTextItem`, `ImageItemBase`, `VTunerPresetsBar`…).
- Événements : les pages reçoivent l'état des modèles (tuner, média, etc.) et mettent à jour
  leurs contrôles par des appels virtuels, par exemple
  `VTunerMainPage → VTunerPresetsBar::SetText`.

**Pages radio** : `VTunerMainPage` (écran principal et barre des présélections),
`VTunerStationListPage`, `VTunerSetupPage`, `VTunerStorePresetPage`,
`VTunerDeletePresetPage`, `VTunerAutoStorePage`, `VTunerStationUpdatePage`. S'y ajoutent des
pages d'atelier (`VETMTuner…`).

**Chemins.** Le HMI ouvre ses images par des chemins relatifs à `/opt` (`gresfiles/…`) et ses
autres fichiers par des chemins absolus. Il n'installe aucun gestionnaire de signal.
`readlink` n'y sert qu'à `find_pid_by_name`.

## 4. Axe 2 : images

**Fichiers.** `/opt/gresfiles/` contient 2 784 images `*_ovg.bin`. C'est un RLE sur des
pixels RGBA 8888 (annexe B), décodé par le HMI lui-même. On y trouve aussi un chemin PNG
(`igdt::LoadPNGFromBuffer` en 0xa5a88), qui n'est pas utilisé ici.

**Enregistrements d'image.** Chaque image du HMI a un enregistrement de 24 octets dans
`.rodata`, en `0x69b5dc + 24 × id`. Il y en a environ 32 000 :

| décalage | type | rôle |
|---|---|---|
| 0x00 | u8 | format (0x41 = RGBA 8888 ; le chargeur connaît aussi 0x03, 0x0b, 0x40, 0x44, 0x45) |
| 0x01 | u8 | bits 0 à 6 : 2 = RLE, 0 = brut |
| 0x08 | u32 | taille du fichier = budget de lecture du décodeur |
| 0x0c, 0x0e | u16, u16 | largeur, hauteur |
| 0x14 | `const char *` | chemin du fichier, et clé du cache de textures |

**Touches de présélection.** Chaque touche a trois images de fond : normal (n), appuyé (p)
et actif (a).

| état | taille | fichier d'origine |
|---|---|---|
| n | 148 × 186, 8 409 octets | `gresfiles/img_btn_tuner_main_preset_01_n_bg_ovg.bin` |
| p | 148 × 186, 8 174 octets | `…_p_bg_ovg.bin` |
| a | 172 × 207, 8 493 octets | `…_a_bg_ovg.bin` |

Les identifiants des enregistrements de la touche *t* (de 0 à 14) sont :
- `n = 30294 + 35·(t div 5) + 4·(t mod 5)` ;
- `p = n + 2` ;
- `a = 30315 + 35·(t div 5) + 3·(t mod 5)`.

Les 45 enregistrements ont été vérifiés un par un. **Les 15 touches pointent sur les trois
mêmes chaînes de chemin**, donc sur les trois mêmes fichiers. Remplacer ces fichiers mettrait
le même logo sur toutes les touches. D'où la redirection, touche par touche et en mémoire, du
champ « chemin » de chaque enregistrement.

**Dessin de la touche.** Le HMI dessine le fond, puis par-dessus le numéro de présélection
en haut à droite et la fréquence. Le logo prend donc place au-dessus du trait de séparation,
à gauche du numéro ou dessous. Géométrie mesurée sur les fonds d'origine :
- corps de la touche : normal 1..146 × 1..131, appuyé 4..143 × 4..128, actif 1..170 × 1..152 ;
- trait de séparation : y = 89, 86 et 104 ;
- numéro : x ≥ 108, y ≤ 40.

**Chargeur d'images (0x325afc).**
- Arguments : `(enregistrement, paramètre de répétition GL, données en mémoire ?, clé,
  entrée de cache)`.
- Pour un fichier RLE : `fopen(chemin)`, puis `malloc(l × h × 4)`. La boucle de décodage
  tourne tant qu'il reste des pixels à écrire et du budget (`taille`).
- Le fichier finit avant que l'image soit pleine : échec, rien n'est envoyé au GPU.
- Le budget s'épuise avant : l'image partiellement remplie est envoyée telle quelle. La
  bibliothèque écrit donc toujours la taille exacte du fichier.
- Ensuite viennent `glGenTextures`, `glTexImage2D(GL_RGBA, GL_UNSIGNED_BYTE)` et `free`.

**Cache de textures (0x326104).** C'est un cache LRU de 100 entrées de 56 octets, en
0xe5080c, dont la clé est *(valeur du pointeur de chemin, largeur, hauteur)*. Une nouvelle
chaîne de chemin donne donc une nouvelle texture. Deux touches de même fréquence partagent
la même chaîne, donc la même texture.

## 5. Axe 3 : tuner et présélections

**Présélections.** Il y en a 15 : 3 pages de 5 touches, avec des tableaux séparés pour la FM
et l'AM.

**`VTunerMainPage::UpdatePresetsInfo` (0x12349c).** La fonction parcourt les touches 0 à 14
et lit chaque fréquence, un mot de 16 bits en unités de 10 kHz, dans l'objet page. Pour
éviter les appels inutiles, elle compare au cache en `this + 0xaa`, remis à zéro au
changement de bande. Ensuite :

- **fréquence FM valide** : le texte est construit par `QString::sprintf("%.1f ", f / 100.0)`,
  suivi du caractère U+F848. Dans la police VW Thesis, ce caractère est le symbole « MHz » ;
  U+F849 est « kHz ». Le texte part à l'entrée 62 de la vtable de `VTunerPresetsBar` :
  `SetText(touche, const QString &, int)`, en 0x2fe344 ;
- **touche vide ou invalide** : entrée 63, `SetText(touche, idTexte 0x1aa4d, int)`, en 0x2fe434.

**Vtable de `VTunerPresetsBar`** : point d'adresse 0x9183e8. Les entrées 62 et 63 sont en
0x9184e0 et 0x9184e4, dans `.rodata`.

**`QString` de Qt 4.7** : `d → {ref, alloc, size @8, data @12, …, array @18}`. La
bibliothèque n'accepte que `data == d + 18` et `1 ≤ size ≤ 24`. Elle lit une fréquence à une
ou deux décimales, suivie de U+F848 ou de « M ».

**Place pour un gestionnaire de logos dans les réglages.** Les pages de réglage
(`VTunerSetupPage`, `VETMTunerSetupMainPage`) sont des pages du même cadre. Y ajouter une
entrée demanderait de créer de nouveaux contrôles, avec leurs identifiants de texte, leurs
images et leurs transitions, dans un code sans symboles, et dans le fil principal de
l'interface. Ce n'est pas fait (voir 7.2).

## 6. Axe 4 : stockage

**Partitions** :
- `/` : racine en lecture seule en marche normale, en écriture pendant les mises à jour.
  `/opt` et `/sysupdate` en font partie ;
- `/pss1`, `/pss2` : UBIFS de 8 Mo, montés `-o sync`, réparés au démarrage par reformatage et
  copie de l'autre (`cp /pss1/* /pss2/`, sans sous-dossiers) ;
- `/tmp` : tmpfs de 5 Mo.

En marche normale, **seul `/pss2` est inscriptible** de façon durable : les logos y sont
stockés.

**Organisation de `/pss2/rcdlogo/`** :

| élément | rôle |
|---|---|
| `fm/index.txt`, `fm/<id>_{n,p,a}.bin` | jeu courant ; l'identifiant est la fréquence (`10430`), ou `s07` pour une station sans fréquence. `index.txt` donne le mode, les noms, et `identifiant état taille` |
| `fm.precedent/` | jeu précédent, pour « restaurer » |
| `fm.nouveau/`, `fm.echange/` | dossiers de travail d'un import ou d'une restauration |
| `dernier_import` | identifiant du dernier jeu traité, venu d'une clé ou du paquet |
| `import_paquet` | identifiant du dernier jeu venu du paquet d'installation |
| `stations.txt` | mode station : noms RDS reçus et appris (partie 12) |
| `essais`, `plantage`, `desactive` | garde-fous du lanceur (partie 8) |
| `journal.txt` (et `journal.1`) | journal, avec rotation à 32 Ko |

**Lecture des clés USB et cartes SD.**
- Un fil de la bibliothèque relit `/proc/mounts` toutes les 2 s : périphériques `/dev/sd*` et
  `/dev/mmcblk*`, hors `/sysupdate`. Il y cherche un dossier `RCDLOGO`, sans tenir compte de
  la casse.
- `manifest.txt` donne un format, `id=…`, une action (`remplacer`, `effacer`, `restaurer`,
  `desactiver`) et des lignes `logo=<fréquence> <nom>`. En mode station, `format=2` ajoute
  `mode=station` et les noms de chaque station : `mots=` et `rds=`.
- Chaque fichier est vérifié avant d'être accepté : taille maximale, RLE qui remplit
  exactement l'image sans octet en trop, dimensions de l'état.
- Le compte rendu est écrit dans `RCDLOGO/resultat.txt` : actions, refus, place, fréquences
  vues, appels.
- Limites : 40 stations, 2 Mo par jeu, 2 Mo laissés libres sur `/pss2`.

**Paquet et clé.** Le dossier du paquet (`/opt/rcdlogo/import`) est relu à chaque démarrage. La
version 1.0 ne retenait qu'un identifiant pour les deux : après un changement de logos par clé,
le démarrage suivant remettait donc ceux du paquet, et une clé « effacer » ou « restaurer »
était défaite de la même façon. La version 2.0 retient à part l'identifiant du paquet
(`import_paquet`) : ses logos sont importés une fois par installation, et ceux d'une clé restent.

**Import atomique.**
1. Tout est validé.
2. Les fichiers sont écrits dans `fm.nouveau`, avec `fsync`.
3. L'ancien `fm.precedent` est supprimé.
4. `fm` devient `fm.precedent` par `rename`, puis `fm.nouveau` devient `fm` par `rename`.
5. Le jeu est rechargé.

Au démarrage, la bibliothèque termine ou annule un échange interrompu. « Effacer » garde le
jeu courant comme précédent. « Restaurer » échange `fm` et `fm.precedent`.

## 7. Axe 5 : faisabilité et réalisation

### 7.1 Solution retenue

```
pwr_agent ──> /opt/hmi  (lanceur, script de moins de 2 Ko)
                │  conditions remplies ?  ──non──> exec /opt/rcdlogo/hmi (HMI d'origine seul)
                └─oui─> LD_PRELOAD=/opt/rcdlogo/librcdlogo.so exec /opt/rcdlogo/hmi
                                 │
             constructeur de la bibliothèque, avant main() :
             1. identité : /proc/self/exe finit par /hmi et a la bonne taille, en-tête ELF,
                16 octets de code à 7 adresses, trois entrées de vtable, chaînes de chemin,
                45 enregistrements. Le moindre écart rend la bibliothèque inactive.
             2. mprotect des pages concernées (dans .rodata, sans code, vérifié), puis
                remplacement des entrées 62 et 63 par des relais
             3. chargement du jeu de /pss2/rcdlogo, fil de fond (clés USB, import)
             4. jeu en mode station seulement : relais des messages du tuner (partie 12)
                                 │
   UpdatePresetsInfo ──> relais 62/63 : note la fréquence de la touche, met à jour ses
                         3 enregistrements (chemin du logo ou chemin d'origine, taille),
                         puis appelle le SetText d'origine
   dessin de la touche ──> chargeur 0x325afc ──> lit le fichier « fond + logo »
```

Les relais ne tiennent le verrou que pour écrire en mémoire. Ils ne font aucune
entrée-sortie, et appellent la fonction d'origine après avoir relâché le verrou. Le chemin
est écrit entre deux barrières mémoire, avec la taille la plus grande des deux pendant la
transition, pour qu'un dessin simultané ne lise jamais une taille trop petite.

### 7.2 Voies écartées

| Voie | Pourquoi elle est écartée |
|---|---|
| Remplacer les images de `gresfiles` | Les 15 touches partagent les trois mêmes fichiers : même logo partout. |
| Modifier le binaire `/opt/hmi` | Copie modifiée de 9,9 Mo à garder en plus de l'original, fragile, invérifiable. |
| Page « logos » dans les réglages du HMI | Il faudrait reconstituer le cadre d'interface propriétaire à partir d'un code sans symboles, avec un risque de plantage dans le fil principal. Remplacée par l'outil PC et la clé. |
| `/etc/ld.so.preload` | La bibliothèque serait chargée dans tous les processus, y compris sysupdate : un défaut bloquerait le chemin de retour. |
| Modifier `launch.sh` ou `pwr_agent` | Toucherait au démarrage de tous les processus. Remplacer `/opt/hmi` seul limite le risque au HMI. |
| Lire le code PI | Il ne sort pas du microcontrôleur de la radio. Il faudrait modifier puis reflasher son programme, sans retour assuré par clé USB (partie 12). |
| Un seul paquet pour toutes les variantes | sysupdate compare la variante du paquet à celle de l'autoradio avant de lancer le moindre script (7.5). |

### 7.3 Fichiers de l'autoradio modifiés ou ajoutés

| Fichier | Changement |
|---|---|
| `/opt/hmi` | remplacé par le lanceur (`appareil/hmi_lanceur.sh`), d'un seul `rename` atomique |
| `/opt/rcdlogo/hmi` | **le HMI d'origine**, même inode que l'ancien `/opt/hmi` (lien physique) |
| `/opt/rcdlogo/librcdlogo.so`, `lanceur.sh`, `VERSION` | bibliothèque et copie du lanceur |
| `/opt/rcdlogo/import/` | logos apportés par le paquet d'installation, importés au premier démarrage |
| `/opt/rcdlogo/sonde/` | images numérotées du paquet sonde (retirées par l'installation) |
| `/opt/rcdlogo/neuf/` | copie en cours de vérification, pendant l'installation seulement |
| `/pss2/rcdlogo/` | logos et état (partie 6) |

Rien d'autre n'est touché : ni bibliothèques, ni scripts de démarrage, ni `/pss2/app_data`
(les réglages du HMI).

### 7.4 Compilation

La bibliothèque est en C (`appareil/librcdlogo.c`). Elle est compilée avec `zig cc`
(clang et en-têtes glibc embarqués, paquet PyPI `ziglang`) :

- `-target arm-linux-gnueabi.2.13 -mcpu=arm926ej_s` : soft-float et ARMv5TE, comme le HMI ;
- `-Wl,-z,lazy` **indispensable**. Avec la liaison immédiate (le défaut de zig), le `ld.so`
  2.13 du firmware saute dans une PLT non résolue au chargement : constaté sous qemu ;
- aucune fonction `__sync_*`, absentes en ARMv5 : la barrière mémoire passe par le helper du
  noyau en 0xffff0fa0 ;
- symboles importés de la glibc tous en GLIBC_2.4, sauf `__isoc99_sscanf@GLIBC_2.7`.
  Bibliothèques requises : `libc.so.6` et `libpthread.so.0`.

Les adresses du HMI ne sont pas recopiées à la main. `appareil/gen_hmi5614.py` les relit dans
le binaire, en vérifiant chaque valeur, et produit `hmi5614.h`.

### 7.5 Paquets installables et fonctionnement de sysupdate

Ce qui suit est vérifié dans le code de sysupdate.

- **Recherche du paquet.** sysupdate monte la clé sur `/sysupdate/mntPoint/`, cherche
  `std_plus_pss-6.5inch*.tar` (`find -maxdepth 2`) et prend le plus récent (`ls -1c`). Il ne
  faut donc qu'un seul `.tar` sur la clé.
- **Début de la mise à jour.** sysupdate remonte `/` en écriture et recopie
  `/pss1/stdplus.ini` dans `/opt` (`ParseInternalMsg`, 0x16d5c). `/pss1/stdplus.ini` est la
  copie durable : rcS la crée depuis `/opt/stdplus.ini` quand elle manque, et pwr_agent y
  écrit une section `[VIP]` d'après ce qu'annonce le microcontrôleur de l'autoradio :
  plateforme (`PQ` ou `MQB`), marque (`VW` ou `SKODA`), vitesse du bus CAN (`HS` ou `LS`)
  et référence, avec `--` pour une valeur qu'il ne connaît pas.
- **Contrôle d'acceptation** (`IsPackageValid`, 0x14760). sysupdate extrait
  `opt/stdplus.ini` du paquet dans `/sysupdate/system/`, puis vérifie deux choses :
  1. la *variante* (`CompareVariety`, 0x12894). Le `PACK_TYPE` du paquet (`VW_PQ_PSS`,
     `VW_PQ_PSS_HS`, `VW_MQB_PSS`, `SKODA_PQ_PSS` ou `SKODA_MQB_PSS`) doit désigner celle de
     l'autoradio. Celle-ci se déduit de la section `[VIP]` : marque et plateforme, plus `_HS`
     pour un VW PQ sur bus CAN rapide. Sans section `[VIP]` reconnue, sysupdate prend le
     `PACK_TYPE` de l'autoradio ;
  2. la *version* (0x11ed4). sysupdate compare l'`AP_VER` du paquet à celui de l'autoradio.
     Plus récent ou plus ancien, le paquet est accepté. **Identique, il est refusé**, sauf si
     une mise à jour précédente est restée en cours (drapeau `FLAG_UPDATE_HOST`,
     `_HOST_ERROR`, `_VIP` ou `_BT`). Un `AP_VER` qui commence par `0` passe toujours pour
     plus récent.

  Les deux refus affichent le même code 6 : « Erreur : conflit de variantes ».
  `SimpleVersionDiff` ne refuse qu'une mise à jour du Bluetooth seul. Sinon, il sert à
  sauter noyau, u-boot ou Bluetooth quand leur version ne change pas.
- **Premier essai, et VariantConflictByPass.** Le 20 décembre 2026, l'autoradio a refusé le
  paquet de diagnostic avec ce message. Son `stdplus.ini` était celui du FR 5614, donc le
  même `AP_VER` (7.4.1.6) que l'autoradio : refus de version. C'est ce que contourne
  VariantConflictByPass. Son `AP_VER` 5.5.9.9 est accepté, et il l'installe dans
  `/opt/stdplus.ini`. Le FR 5614 devient alors une version plus récente. Le FR 5614 avait
  vraisemblablement été refusé, la première fois, pour la même raison. Les deux paquets
  portent `PACK_TYPE=VW_PQ_PSS` et ont été acceptés : la variante de cet autoradio est donc
  très probablement `VW_PQ_PSS`. Le rapport de diagnostic l'a confirmé (7.6).
- **Correction.** Le `opt/stdplus.ini` des paquets rcdlogo est celui du FR 5614 avec
  `AP_VER=0.1.0.0` et la variante choisie (option `--variante`, `VW_PQ_PSS` par défaut).
  L'extraction le copie dans `/opt`. Le script d'avant met donc de côté celui de l'autoradio
  (`/sysupdate/rcdlogo_stdplus.ini`), et le script d'après le remet aussitôt. L'autoradio
  garde sa version, son codage et sa section `[VIP]`, et le paquet suivant reste accepté. Le
  fichier est rangé en dernier dans le `.tar` : une extraction interrompue ne l'atteint pas,
  et rcS recopie alors dans `/pss1` celui de l'autoradio.
- **`config.txt`** : `kernel/bootloader/vip/bt_update:0`, `middleware_update:1`,
  `[file]:[opt]`. Sans `middleware_update:1`, rien n'est extrait.
- **Déroulé** (`StartUpdate`, 0x16090), pour un paquet qui n'a que `middleware_update:1` :
  1. `script/before_app_update.sh`, lancé par `system()` : le script doit être exécutable
     (mode 0755 dans le `.tar`), et son code de retour est ignoré. sysupdate note ensuite le
     codage de l'autoradio (`CODINGS` de `/opt/stdplus.ini`) dans `/sysupdate/update_info.ini` ;
  2. `HostAppUpdate` (0x1359c) :
     - sauvegarde de la chaîne de mise à jour dans `/sysupdate/backup` : vmf, hal_init,
       sysupdate, vgw, `stdplus.ini` et leurs bibliothèques, pas le HMI. Elle est sautée si
       le drapeau vaut déjà `FLAG_UPDATE_HOST_ERROR` ;
     - drapeau `FLAG_UPDATE_HOST_ERROR` ;
     - pour chaque `[file]`, `tar -xvf <paquet> <dossier> -C /` : fusion, rien n'est
       supprimé. Pour `opt`, `rm /pss1/stdplus.ini`, que rcS recopie depuis `/opt` au
       démarrage suivant ;
     - `chmod +x /opt/*` ;
     - si tous les `tar` ont réussi : drapeau `FLAG_UPDATE_HOST`, sauvegarde effacée ;
  3. **seulement si l'extraction a réussi** : `script/after_app_update.sh`, code de retour
     ignoré. sysupdate réécrit ensuite le codage (`CODINGS`, `BT`, `RVC`) dans
     `/opt/stdplus.ini`, puis fait `sync` ;
  4. sysupdate signale la fin de la mise à jour (`SendUpdateStatus(3)`).

  Dans le binaire, l'appel du script d'après est placé avant celui de `HostAppUpdate`, car le
  compilateur a rangé plus loin les blocs conditionnels : seul compte l'ordre d'exécution
  ci-dessus.

  **Si une extraction échoue, sysupdate s'arrête là** : le script d'après n'est pas lancé et le
  drapeau reste à `FLAG_UPDATE_HOST_ERROR`. Il reste aussi à cette valeur après une coupure.
  Au démarrage suivant, rcS restaure la chaîne de mise à jour et relance le mode mise à jour.

**Quatre paquets**, tous avec le `stdplus.ini` décrit ci-dessus. Chaque script d'avant garde
celui de l'autoradio, chaque script d'après commence par le remettre. Le dossier `opt` d'un
paquet ne contient rien d'autre : ce qu'il installe voyage dans `script/rcdlogo/`, que
sysupdate extrait dans son dossier de travail (`/sysupdate/system/`) avant de lancer le premier
script. **Rien n'arrive donc dans `/opt` avant les contrôles.** sysupdate efface ce dossier de
travail à la fin d'une mise à jour réussie (0x16304).

| Paquet | Contenu | Rôle |
|---|---|---|
| `installation` (80 Ko sans logos, 1 120 Ko avec 15) | bibliothèque, lanceur et, au besoin, logos | contrôle l'autoradio, puis installe ou met à jour ; seul nécessaire |
| `desinstallation` (20 Ko) | rien | remet le HMI d'origine, supprime `/opt/rcdlogo` et `/pss2/rcdlogo` |
| `diagnostic` (20 Ko) | rien | dépannage : copie sur la clé `df`, montages, `stdplus.ini` (section `[VIP]` comprise), liste des commandes, `ps`, `dmesg`, journal, noms RDS appris et `/opt/hmi` |
| `sonde` (650 Ko) | bibliothèque, lanceur, 45 images numérotées | dépannage : mêmes contrôles, puis touches numérotées T1 à T15 |

Deux commandes de l'outil les fabriquent. `preparer` écrit sur une clé le paquet d'installation avec
les logos de l'utilisateur. `paquets` écrit les quatre dans un dossier, sans aucune station : ils sont
alors les mêmes dans toutes les régions et tous les pays, et le paquet d'installation garde les logos
déjà présents dans l'autoradio.

**Paquet d'installation : les contrôles.** Le script d'avant les fait tous, dans cet ordre, et
n'écrit rien dans la mémoire de l'autoradio, à part la copie de `stdplus.ini` dans
`/sysupdate`. Ce qui ne peut pas être vérifié compte comme un échec.

| Contrôle | Condition | Moyen |
|---|---|---|
| commandes | les 18 commandes utilisées par les scripts existent | `command -v` |
| HMI | `/opt/hmi` est le HMI 5614 (taille et MD5), ou bien le lanceur est en place avec ce HMI dans `/opt/rcdlogo` | `md5sum` |
| variante | celle de l'autoradio, déterminée comme le fait sysupdate, est celle du paquet | `[VIP]` et `PACK_TYPE` de `stdplus.ini` |
| fichiers du paquet | tous présents et intacts | liste de MD5, elle-même vérifiée par un MD5 écrit dans le script |
| bibliothèque | le chargeur de l'autoradio trouve toutes les bibliothèques, versions et fonctions dont elle a besoin | `/lib/ld-linux.so.3` en mode trace, celui de `ldd` : rien n'est exécuté |
| place sur `/` | taille du HMI + 1 Mo + fichiers du paquet : 11 848 Ko avec 15 logos | `df` |
| place sur `/pss2` | logos + 2 Mo gardés libres : 3 220 Ko avec 15 logos | `df`, en comptant comme libre le jeu précédent, que l'import efface |

La marge sur `/` permet de réinstaller plus tard le firmware d'origine sans désinstaller : son
`tar` écrira un nouveau `/opt/hmi` pendant que l'ancien reste dans `/opt/rcdlogo/hmi`.

**Paquet d'installation : l'installation.** Si un seul contrôle échoue, le script d'après
n'installe rien. sysupdate ignore les codes de retour, et son écran annonce une mise à jour
réussie dans tous les cas : **c'est `RCDLOGO_installation.txt`, sur la clé, qui dit ce qui a été
fait.** Chaque ligne « ÉCHEC » y est suivie de ce qu'il faut faire, et la dernière ligne est
« INSTALLATION TERMINÉE » ou « INSTALLATION ARRÊTÉE : rien n'a été modifié sur l'autoradio ».
Si tout est bon :

1. les fichiers sont copiés dans `/opt/rcdlogo/neuf`, relus et comparés à la liste de MD5 ;
2. le HMI d'origine reçoit son second nom, `/opt/rcdlogo/hmi`, par lien physique ;
3. les fichiers prennent leur place par `rename` ;
4. le lanceur devient `/opt/hmi` par `rename` : `/opt/hmi` n'est donc jamais absent ;
5. les garde-fous sont remis à zéro.

Une erreur en route remet l'état d'avant. Le même paquet installe, réinstalle ou met à jour,
y compris par-dessus la version 1.0.

**Un paquet par variante.** sysupdate refuse un paquet dont le `PACK_TYPE` ne désigne pas la
variante de l'autoradio, avant de lancer le moindre script : aucun paquet ne peut convenir à
toutes. Seul `UPDATE_BT_ONLY` échappe à cette comparaison, mais il engage la mise à jour du
module Bluetooth : il est exclu. Le contenu du paquet est le même pour les cinq variantes, et
une variante erronée ne présente aucun risque : « conflit de variantes », rien n'est modifié.

### 7.6 Ce que le diagnostic a relevé sur l'autoradio

Le paquet de diagnostic, en `AP_VER` 0.1.0.0, a été accepté le 20 décembre 2026. La trace
laissée sur la clé montre les deux scripts : `stdplus.ini` mis de côté, rapport écrit, puis
`stdplus.ini` remis en place.

- **Mode mise à jour.** Les scripts tournent après un redémarrage : drapeau
  `FLAG_UPDATE_HOST`, vmf, vgw et sysupdate actifs, pas de HMI. L'horloge est alors en 1970.
- **HMI.** `/opt/hmi` est celui du FR 5614 analysé (même MD5). Ni `/opt/rcdlogo` ni
  `/pss2/rcdlogo` n'existent.
- **Commandes.** `/bin/sh` est bash, qui suit les règles POSIX sous ce nom ; les autres
  commandes viennent de busybox 1.20.2. Toutes celles que les scripts utilisent existent.
- **Stockage.** `/` est un volume UBIFS (`ubi0:rootfs`) avec 35 240 Ko libres, pour 11 848
  exigés par l'installation avec 15 logos. `/pss1` et `/pss2` sont deux volumes UBIFS de
  5 960 Ko, dont 5 296 Ko libres sur `/pss2`, pour 3 220 exigés. Le noyau ne signale aucun bloc défectueux ou corrompu sur les
  trois volumes.
- **Variante.** La section `[VIP]` porte `PLAT=PQ`, `BRAND=--` et `CANSPEED=--` : le
  microcontrôleur annonce une marque et une vitesse de bus que pwr_agent ne connaît pas.
  sysupdate ne reconnaît donc pas la combinaison et prend le `PACK_TYPE` de l'autoradio,
  `VW_PQ_PSS`, la variante par défaut de l'outil PC. Les autres variantes seraient toutes
  refusées par cet autoradio.
- **`flag.ini` sans fin de ligne.** sysupdate écrit le drapeau sans retour à la ligne. Dans
  le rapport, le titre suivant s'est donc collé à sa valeur
  (`FLAG_UPDATE_HOST=== stdplus.ini`). L'outil PC du 20 décembre ne trouvait plus la section
  `stdplus.ini` et concluait à tort à une variante illisible. Depuis le 21 décembre, l'outil
  remet ce titre sur sa ligne. Un test reproduit le rapport de l'autoradio, et le simulateur
  écrit le drapeau comme sysupdate.
- **Écran de mise à jour en portugais** (« atualização do software concluída »). sysupdate
  prend sa langue dans un réglage de l'autoradio. Il le lit au début de la mise à jour
  (réponse `UPDATE_INTERNAL_MSG_PSS_READ_RESPONSE`, élément 0x4b, traitée en 0x174e4) et le
  note dans `/sysupdate/update_info.ini` (`CURRENT_LANG`, ici 2). À défaut, il prend 1, ou 0
  selon la variante. Sur cet autoradio, ce réglage ne correspond pas à la langue de
  l'interface. Il est sans effet sur rcdlogo.

## 8. Sécurité : garde-fous et retour en arrière

1. **Contrôles avant installation** (7.5). Une condition manquante arrête tout, sans rien
   modifier.
2. **Contrôle d'identité** à chaque démarrage. Sur un autre logiciel que le 5614 analysé, la
   bibliothèque ne modifie rien et le note dans le journal.
3. **Plantage.** Un gestionnaire de `SIGSEGV`, `SIGBUS`, `SIGILL`, `SIGFPE` et `SIGABRT`
   écrit `/pss2/rcdlogo/plantage` dans deux cas :
   - le plantage survient dans un fil de la bibliothèque, ou pendant qu'elle lit un message du
     tuner (mode station) ;
   - il survient dans n'importe quel fil moins de 20 s après la pose d'un logo, quand le
     chargeur du HMI lit nos fichiers.

   Le gestionnaire passe ensuite la main au comportement d'origine. Au démarrage suivant, le
   lanceur démarre le HMI d'origine seul, jusqu'à la réinstallation du paquet.
4. **Démarrages non confirmés.** Le lanceur compte les démarrages avec bibliothèque, et
   celle-ci remet le compteur à zéro après 30 s de fonctionnement. Après trois démarrages non
   confirmés, le suivant se fait sans bibliothèque. Une bibliothèque absente ou corrompue est
   ignorée par `ld.so`, qui démarre quand même le HMI : vérifié avec le `ld.so` 2.13 du
   firmware.

   Le lanceur de la version 1.0 avait ici un défaut, corrigé dans la 2.0. Si `/pss2` ne pouvait
   plus être écrit juste après trois démarrages non confirmés, la remise à zéro du compteur
   échouait, le shell arrêtait le script, et le HMI n'aurait pas démarré. Le cas est très rare,
   mais il aurait laissé l'autoradio sans écran.
5. **Mode fréquence** : une clé exportée dans ce mode retire le relais des messages du tuner et
   ramène au fonctionnement de la version 1.0, sans mise à jour.
6. **Clé « désactiver »** : touches d'origine immédiatement, puis HMI sans bibliothèque.
7. **Paquet de désinstallation** : le HMI d'origine retrouve son nom par un `rename`,
   c'est-à-dire le même fichier qu'au départ, et tout ce que rcdlogo a écrit est supprimé.
8. **Version 1.0** : son paquet d'installation passe aussi par-dessus la 2.0 et remet ses
   propres fichiers et logos.
9. **Firmware d'origine** : réinstallable à tout moment par la procédure habituelle (place
   vérifiée à l'installation). sysupdate refuse une version identique à celle installée :
   il faut donc d'abord VariantConflictByPass, puis le FR 5614, comme la première fois
   (7.5). Ce paquet efface `/pss2/app_data`, comme toujours. Il laisse `/opt/rcdlogo` et
   `/pss2/rcdlogo`, que le paquet de désinstallation retire ensuite.

Cas non couvert : si `/opt/rcdlogo/hmi` disparaissait avec le lanceur en place, plus rien ne
pourrait démarrer le HMI. Seuls nos scripts y touchent, et ils le vérifient. Le risque de
corruption de ce fichier est celui de l'ancien `/opt/hmi`.

## 9. Tests réalisés

Tous sont rejouables par `appareil/test/tout_tester.sh`, en une minute environ : il fabrique ses
logos d'essai, les clés des deux modes et, pour les cinq variantes, les paquets et une clé
d'installation, puis lance tout en parallèle.

| Test | Ce qu'il prouve | Résultat |
|---|---|---|
| `simuler_paquets.sh` | Les paquets passent par une reproduction de sysupdate : contrôle d'acceptation (variante, version), `StartUpdate`, `HostAppUpdate`, recopies de `stdplus.ini` par sysupdate, rcS et pwr_agent. Le chargeur de bibliothèques est celui du firmware, sous qemu. Scénarios : autoradio neuf, réinstallation, paquet sans station (autoradio neuf, ou qui a déjà des logos), désinstallation, mise à jour depuis la 1.0, sonde, **chaque condition non remplie** (HMI d'un autre firmware, HMI absent ou modifié, autre variante, fichier abîmé ou manquant, bibliothèque refusée, place insuffisante ou illisible, mémoire fermée en écriture, commande absente), erreurs en cours d'installation, coupures de courant, firmware d'origine réinstallé par-dessus, paquet de même `AP_VER` refusé. À chaque refus, la mémoire de l'autoradio est comparée avant et après : strictement inchangée | 217 vérifications sur 217 pour chacune des cinq variantes, face à un autoradio de cette variante, sous bash, l'ash de busybox ou dash ; avec les vrais paquets de la 1.0 et de la 2.0 et les 15 logos de la liste, 228 sur 228, dont le passage de la 1.0 à la 2.0, le retour à la 1.0, puis la désinstallation |
| `autotest.sh` (qemu-arm, vrai `/opt/hmi`, glibc 2.13 et bibliothèques du firmware) | contrôle d'identité, modification de la vtable, import de 15 logos depuis un dossier `RCDLOGO`, appels des entrées 62 et 63 *par la vtable modifiée*, enregistrements redirigés puis rendus, même chaîne pour une même fréquence | OK, 0 erreur |
| idem, chargeur d'images | **le chargeur du HMI (0x325afc) exécuté tel quel**, appels GL capturés : nos fichiers donnent, pour les 3 états, des pixels identiques à ceux composés par l'outil PC ; les fonds d'origine sont décodés comme par notre décodeur ; un fichier tronqué est refusé sans envoi au GPU | OK |
| idem, mode station | messages du tuner fabriqués, passés *par la vtable modifiée* : station reconnue sur une autre fréquence, dans la liste FM et sans fréquence connue, autre station sur une fréquence de la liste, passage en AM, message tronqué, noms relus après un redémarrage, retour au mode fréquence avec l'entrée de vtable d'origine ; stations à 65.0, 76.1 (Japon) et 108.0 MHz acceptées | OK |
| idem, imports | logos du paquet, puis d'une clé, puis redémarrage : ceux de la clé restent (le défaut de la 1.0 est reproduit si l'on remet son code) ; jeu de logos et index de la 1.0 relus par la 2.0 | OK |
| idem, plantage | `SIGSEGV` juste après la pose des logos, puis pendant la lecture d'un message du tuner : marqueur `plantage` écrit avant la fin du processus | OK |
| `tester_stations.sh` | règles du mode station (partie 12) : secours par la fréquence, changement de région, noms défilants, noms abrégés, apprentissage, liste modifiée, données hostiles, écritures limitées ; compilé avec un détecteur de comportements indéfinis | 89 sur 89 |
| `verifier_elf.py` | ARM 32 bits soft-float, liaison paresseuse, pas de TLS, bibliothèques et versions de symboles présentes dans le firmware, rien au-delà de GLIBC_2.13 | OK |
| `tester_lanceur.sh` | 16 cas du lanceur : compteur, marqueurs, fichiers non inscriptibles, dossier recréé, bibliothèque absente ou corrompue, arguments et dossier courant transmis | 16 sur 16, sous bash, ash et dash |
| `tester_outil_pc.py` | outil PC : stations d'après le nom des images (toutes les écritures, toute la bande FM, fréquence absente ou fausse, image illisible), listes de stations (RTF de TextEdit, texte aux accents décomposés comme sur Mac, CSV d'Excel), noms RDS, clé préparée en une commande, autre paquet sur la clé refusé, clé absente refusée sans rien créer, fichiers cachés du Mac ignorés, contenu et MD5 des paquets, aucune station dans ceux de la commande `paquets` ni dans le texte qui les accompagne, variantes, lecture du rapport de diagnostic, tel que l'écrit l'autoradio | 80 sur 80, sous Python 3.8, 3.9, 3.12 et 3.13 |
| `rcdlogo.py diagnostic` sur le rapport de l'autoradio du 20 décembre | les six contrôles sont bons | « Rien ne s'oppose à l'installation » |

Autres vérifications faites pendant l'analyse :
- vrais paquets (1.0, puis 2.0, puis désinstallation) déroulés dans une racine isolée, avec les
  vrais chemins, bash, les commandes de busybox 1.20.0 et ce qui a été relevé sur l'autoradio
  (`df`, montages, `stdplus.ini`) : sept contrôles « OK », la 1.0 reconnue et mise à jour, puis
  le HMI d'origine rendu et `stdplus.ini` inchangé ;
- les 45 enregistrements des touches relus dans le binaire ;
- pages modifiées par `mprotect` entièrement dans `.rodata` ;
- comportement de sysupdate (drapeaux, contrôle d'acceptation, extraction, scripts, ménage final)
  lu dans son code ;
- aperçus des trois pages contrôlés à l'œil.

## 10. Essai sur l'autoradio

Un seul autoradio, de variante `VW_PQ_PSS`, dans une région de montagne où des stations étrangères
partagent des fréquences avec les stations locales. La 2.0 y a été installée par-dessus la 1.0.

### 10.1 Ce qui est validé

- **Le paquet unique.** `RCDLOGO_installation.txt` montre sept lignes « OK », dont la 1.0 reconnue et
  la bibliothèque acceptée par le chargeur de l'autoradio, puis « INSTALLATION TERMINÉE ». Il restait
  34 020 Ko sur `/` et 5 224 Ko sur `/pss2`, pour 11 848 et 3 220 nécessaires.
- **L'import par clé.** Les 15 logos sont en place, et une clé déjà importée n'est pas reprise.
- **La réception des noms RDS** par les messages prévus : un nom a été reçu sur 19 fréquences.
- **La reconnaissance des stations** : les 15 de la liste l'ont été par leur nom, sans aucune ligne
  « Nom RDS ». Sept noms abrégés ont été appris à l'écoute (« INTER », « NOSTALGI », « CULTURE »…).
- **Le suivi d'une station sur une autre fréquence** : quatre fréquences hors de la liste sont
  rattachées au bon logo (92.3, 96.8, 101.7 et 106.7 MHz).
- **Le mode fréquence, et le passage d'un mode à l'autre par clé, sans mise à jour.** Les logos retirés
  en mode station (10.2) sont revenus, chacun quand sa station a été sélectionnée.

### 10.2 Trois logos retirés en mode station

| Fréquence | Station de la liste | Nom reçu | Explication |
|---|---|---|---|
| 95.9 MHz | France Inter | `KISSKISS` | une autre station a pris le dessus : règle voulue |
| 92.7 MHz | Chérie FM | `TRS-TELE` | même cas ; le logo n'a disparu qu'après le délai de 30 s |
| 89.7 MHz | Skyrock | `CYROCK` | vrai nom mal reçu, pris pour celui d'une autre station : **défaut** |

La règle des 30 s suppose qu'un nom déformé ne dure pas. C'est faux quand le signal est faible :
« ICUSRCFM », déformation de « ICI RCFM », a même été appris comme un nom de RCFM.

### 10.3 Ce qui reste à valider

1. **La désinstallation et les variantes autres que `VW_PQ_PSS`**, testées en émulation seulement.
2. **Le mode station dans une autre région.**
3. **La relance du HMI** par `pwr_agent` après un plantage, qui n'a pas pu être établie dans le
   code.

## 11. Limites connues

- Uniquement le logiciel FR 5614 de ce `.tar`, par contrôle MD5 et contrôle d'identité. Un
  autre logiciel demanderait de refaire l'analyse des adresses.
- FM seulement. L'AM garde les touches d'origine.
- Un paquet par variante d'autoradio (7.5). Pour une autre variante que `VW_PQ_PSS`, il faut le
  refaire avec `--variante`.
- Le HMI dessine toujours le numéro de présélection et la fréquence sur la touche. Les
  masquer demanderait de toucher au dessin du texte, ce qui n'a pas été étudié.
- **Mode fréquence** : les fréquences données ne valent que pour leur région. Ailleurs, la même
  station est sur une autre, et une autre station peut occuper l'une d'elles : il faut une clé par
  région.
- **L'outil et les comptes rendus de l'autoradio sont en français.** Le mode d'emploi existe aussi en
  anglais, et traduit leurs messages.
- **Mode station** : ses limites sont en 12.4.
- Le HMI affiche les fréquences avec une décimale (`%.1f`) : une station au pas de 50 kHz,
  par exemple 104.25, se lit « 104.2 » sur la touche. L'outil y rattache son logo.
- Pas de page de gestion sur l'écran de l'autoradio : tout passe par le PC et la clé.

## 12. Identité de la station : PI, ECC et nom RDS

La question posée : associer le logo au code PI de la station (et à l'ECC, qui lève l'ambiguïté
entre pays), plutôt qu'à sa fréquence.

### 12.1 Où vont les données RDS

Le tuner est piloté par le microcontrôleur Renesas RH850 (`vipImage.bin`), pas par le processeur
qui fait tourner Linux et le HMI. Son code, désassemblé, montre que :

- il reçoit les blocs RDS A, B, C et D du tuner (0x30bb6) ;
- **le PI (bloc A) est décodé** (0x30da2), validé après deux réceptions identiques, puis rangé en
  mémoire interne (0xfee008c2), ainsi que dans une table de 60 stations (0xfee00ab2) ;
- il n'exploite que les groupes 0, qui portent le nom de la station (PS, 8 caractères, 0x30e18).
  **Aucun code ne lit le groupe 1A : l'ECC est ignoré** ;
- il envoie au HMI les messages du tuner 0x3b à 0x44 (fonction d'envoi 0x1cac2). **Aucun ne
  contient le PI** ;
- ses quinze groupes de commandes (table 0x56814) ne permettent pas de relire sa mémoire vive à
  une adresse donnée.

Deux messages identifient les stations, par la fréquence et le nom RDS seulement :

| Message | Contenu |
|---|---|
| 0x3d, station écoutée | fréquence (pas de 10 kHz), nom RDS, bande, numéro de présélection |
| 0x40, liste FM | jusqu'à 60 stations, en deux pages : fréquence, présélection ou non, nom RDS |

### 12.2 Ce que demanderait le PI

Il faudrait modifier le programme du microcontrôleur (code sans symboles, sans outil du
fabricant) pour ajouter le PI à un message, puis reflasher ce microcontrôleur. L'ECC demanderait
en plus d'écrire un décodeur du groupe 1A. Ce microcontrôleur gère aussi le bus CAN. S'il ne
redémarrait pas, il n'y aurait vraisemblablement plus de retour possible par clé USB (déduction,
non essayée). C'est contraire à la condition de départ, pouvoir revenir en arrière facilement :
**ce n'est pas fait, et c'est déconseillé.**

### 12.3 Ce qui est fait : le mode station

Le nom RDS joue le rôle prévu pour le PI, et la fréquence sert de secours.

**Lecture.** Les messages du tuner arrivent au HMI par `VAMFMProxy::RecieveVmfMsg(this, groupe,
événement, données, longueur)` (0xae778), l'entrée 3 de la vtable de `VAMFMProxy` (0x3fe09c). En
mode station, cette entrée pointe sur un relais qui lit fréquences et noms, puis appelle
toujours la fonction d'origine avec les mêmes arguments. En mode fréquence, l'entrée n'est pas
modifiée. Les longueurs sont vérifiées avant toute lecture, et le relais ne fait aucune
entrée-sortie.

**Choix du logo** (`appareil/stations.c`), pour une fréquence et le nom reçu dessus :

1. **aucun nom reçu** : logo de la fréquence dans la liste. C'est le secours ;
2. **nom d'une station de la liste** : son logo, quelle que soit la fréquence ;
3. **nom inconnu** : aucun logo si la station attendue sur cette fréquence a déjà été reconnue
   par son nom, car c'en est donc une autre. Sinon, logo de la fréquence.

**Noms qui défilent.** Certaines stations font passer du texte dans leur nom RDS. Un nom qui
contredit le logo affiché ne compte donc qu'après 30 s sans changement, et une station dont le
nom défile ne perd jamais son logo pour un nom inconnu.

**Noms abrégés.** Un nom RDS tient en 8 caractères : « NOSTALGI », « INTER ». Un nom qui ressemble
à celui de la liste est accepté sur la fréquence de la station. Après 30 s d'écoute, il est
appris et vaut sur toutes les fréquences, sauf s'il pourrait désigner une autre station de la
liste. On peut aussi donner les noms dans la liste (« Nom RDS : INTER, FRINTER » ; `ICI*` accepte
tout nom qui commence par ICI).

**Changements de fréquence et de région.** Quand la fréquence change, le microcontrôleur efface
l'ancien nom avant d'annoncer la nouvelle fréquence (0x3300a) : la station suivante n'hérite
donc pas du nom de la précédente. Si cela arrivait quand même, la règle des 30 s laisserait au
vrai nom le temps d'arriver, sur les fréquences de la liste. Les noms reçus et appris sont
gardés dans `/pss2/rcdlogo/stations.txt`, écrit au plus une fois par minute et seulement si
quelque chose a changé : ils sont là dès le démarrage suivant.

**Contrôle.** `resultat.txt` donne, sur la clé, les noms reçus fréquence par fréquence, le logo
choisi pour chacun, et les stations de la liste déjà reconnues.

### 12.4 Nom RDS et PI comparés

| | Code PI | Nom RDS |
|---|---|---|
| reçu par le HMI | non | oui, pour la station écoutée et la liste FM |
| d'une région à l'autre | peut changer (variantes régionales) | en général le même ; `ICI*` couvre les variantes d'un réseau |
| d'un pays à l'autre | réutilisé, d'où l'ECC | deux stations peuvent porter le même nom |
| stabilité | fixe | peut défiler (règle des 30 s), ou arriver déformé si le signal est faible |

Limites du mode station :

- **là où plusieurs stations se disputent une fréquence, ou si le signal est faible, le mode fréquence
  convient mieux.** Le logo disparaît quand une autre station prend le dessus. Il peut aussi
  disparaître quand le nom de la bonne station arrive déformé et reste ainsi 30 s (10.2) ; il revient
  dès que le vrai nom est reçu. Accepter un nom presque identique corrigerait ce second cas : ce n'est
  pas fait ;
- une station sans RDS, ou dont le nom RDS n'a rien à voir avec celui de la liste, garde le logo
  de sa fréquence. La ligne « Nom RDS » de la liste règle le second cas ;
- deux stations différentes de même nom RDS ont le même logo ;
- une présélection qui n'a jamais été écoutée n'a de nom que lorsque la radio met à jour sa liste
  FM. En attendant, c'est le logo de la fréquence. À l'arrivée dans une autre région, une touche
  peut donc montrer un logo faux jusqu'à ce que la radio reçoive son nom ;
- un nom long (France Inter, Nostalgie, Jazz Radio…) n'est reconnu ailleurs qu'après 30 s
  d'écoute sur sa fréquence de la liste, ou avec une ligne « Nom RDS ».

## Annexe A : adresses (logiciel 5614)

| Élément | Adresse |
|---|---|
| `VTunerMainPage::UpdatePresetsInfo` | 0x0012349c |
| `VTunerPresetsBar::SetText(QString)`, entrée 62 | 0x002fe344, entrée en 0x009184e0 |
| `VTunerPresetsBar::SetText(id)`, entrée 63 | 0x002fe434, entrée en 0x009184e4 |
| vtable `VTunerPresetsBar` (point d'adresse) | 0x009183e8 |
| chargeur d'images | 0x00325afc |
| cache de textures (fonction, tableau) | 0x00326104, 0x00e5080c (100 × 56 octets) |
| table des enregistrements d'image | 0x0069b5dc + 24 × id |
| chaînes des fonds n, p, a | 0x008d2ad0, 0x008d2b38, 0x008d2bd4 |
| GOT des fonctions GL du chargeur | voir `appareil/hmi5614.h` |
| `VAMFMProxy::RecieveVmfMsg` (messages du tuner), entrée 3 de sa vtable | 0x000ae778, entrée en 0x003fe09c |
| appel de `RecieveVmfMsg` par le fil `VmfThread` | 0x000604a4 |
| microcontrôleur (`vipImage.bin`) : blocs RDS, PI, nom | 0x30bb6, 0x30da2, 0x30e18 |
| microcontrôleur : PI de la station écoutée, table des stations | 0xfee008c2, 0xfee00ab2 (10 octets par station) |
| microcontrôleur : fin d'un réglage, effacement du nom si la fréquence a changé | 0x3300a (fréquence écrite par 0x3164a) |
| microcontrôleur : messages 0x3d et 0x40, envoi au HMI, table des commandes | 0x3185e, 0x31af8, 0x1cac2, 0x56814 |
| sysupdate : `StartUpdate`, scripts d'avant et d'après, ménage final | 0x16090, 0x15ea0, 0x15f90, 0x16304 |
| sysupdate : `HostAppUpdate`, `BackupHostUpdateApp`, `ExtractFileToDir`, `SetRecoveryFlag` | 0x1359c, 0x12f48, 0x19068, 0x106b0 |
| sysupdate : lecture de `config.txt` (octets `kernel`, `bootloader`, `middleware`, `vip`, `bt` en +0x6b à +0x6f) | 0x10f08 |
| sysupdate : `ParseInternalMsg`, dont la copie de `/pss1/stdplus.ini` dans `/opt` au début de la mise à jour | 0x16d5c (copie en 0x175c4) |
| sysupdate : `IsPackageValid`, `CompareVariety` | 0x14760, 0x12894 |
| sysupdate : variante de l'autoradio (`[VIP]`, sinon `PACK_TYPE`), variante du paquet | 0x1242c, 0x12224 |
| sysupdate : comparaison des `AP_VER`, lecture de celui de l'autoradio et du paquet | 0x11ed4, 0x12964, 0x12a34 |
| sysupdate : `GetRecoveryFlag` (1 `HOST`, 2 `HOST_ERROR`, 3 `BT`, 4 `VIP`, 5 `SUCCESS`, 0 autre) | 0xfe5c |
| sysupdate : langue de l'écran de mise à jour (`CURRENT_LANG` de `/sysupdate/update_info.ini`) : réception, écriture, relecture (1 par défaut) | 0x174e4, 0x14f48, 0x14fe4 |
| pwr_agent : écriture de la section `[VIP]` de `/pss1/stdplus.ini`, appelée à réception des données du microcontrôleur | 0xf6f0 (appel en 0xbd14) |
| pwr_agent : table des processus | 0x1b6e0 |

## Annexe B : format des fichiers `*_ovg.bin`

C'est une suite de paquets sans en-tête : dimensions et taille sont dans l'enregistrement
d'image. Les pixels sont en RGBA 8888, ligne par ligne.

- octet de commande `c` avec `c & 0x80` : répéter `(c & 0x7f) + 1` fois le pixel de 4
  octets qui suit ;
- sinon : `c + 1` pixels de 4 octets suivent tels quels.

L'outil PC encode des paquets de 1 à 128 pixels. Il vérifie que chaque fichier se décode
exactement en l'image composée, et la bibliothèque revérifie à l'import qu'il remplit l'image
sans octet en trop.
