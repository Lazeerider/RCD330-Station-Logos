# Logos FM pour autoradio RCD330 (firmware FR 5614)

*English version: [README.md](README.md)*

Ce projet affiche le logo de chaque station FM sur les 15 touches de présélection de l'écran
radio du RCD330, comme sur les autoradios MIB. Tout se prépare sur un Mac, un PC Windows ou
un PC Linux, puis passe dans l'autoradio par une clé USB ou une carte SD.

**Il sert dans toutes les régions et tous les pays.** Le logo fourni n'est qu'un exemple, pris
dans une région de France : vous mettez les vôtres, avec les fréquences qu'affiche votre autoradio.

## Soutenir le projet ❤️

Ce projet est entièrement gratuit et le restera. Si vous appréciez mon travail et souhaitez soutenir le développement de mes projets, vous pouvez m'offrir un café sur Ko-fi. Chaque contribution est libre et appréciée. Merci !

☕ https://ko-fi.com/lazeerider

## En bref

1. Vérifiez que votre autoradio est compatible (voir « Compatibilité »).
2. Réunissez le firmware d'origine et vos logos (voir « Ce qu'il vous faut »).
3. Nommez chaque logo avec la fréquence de sa station, celle que votre autoradio affiche :
   `98.0 Ma radio.png` (voir « Préparer vos logos »).
4. Lancez une commande sur l'ordinateur (voir « Installer »). Elle écrit sur la clé USB le paquet
   d'installation, `std_plus_pss-6.5inch_RCDLOGO_installation.tar`, avec vos logos dedans.
5. Dans la voiture, branchez la clé et lancez la mise à jour du logiciel. Le paquet contrôle
   l'autoradio, et n'installe que si tout est bon.
6. Lisez le compte rendu que l'autoradio a écrit sur la clé.

Vous n'avez donc pas de `.tar` à choisir pour installer : la commande met le bon sur la clé. Les
autres servent à revenir en arrière ou à dépanner (voir « Les fichiers `.tar` »).

## Avertissement

- **À vos risques.** Ce projet modifie le logiciel de l'autoradio. Il prévoit plusieurs
  façons de revenir en arrière (voir « Revenir en arrière »), mais aucune garantie n'est
  donnée.
- **Projet indépendant**, sans lien avec Volkswagen ni avec le fabricant de l'autoradio.
- **État des tests.** Le paquet d'installation, le mode fréquence et le mode station ont été essayés
  sur un vrai RCD330, de variante `VW_PQ_PSS`. Les autres variantes et la désinstallation n'ont été
  testées qu'en émulation, avec le vrai programme de l'écran et les vraies bibliothèques du firmware.

## Compatibilité

- **Firmware** : `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW` uniquement (« Software 5614 » dans
  les informations système). Le paquet d'installation vérifie l'empreinte du programme de
  l'écran et refuse tout autre firmware.
- **Variantes** : `VW_PQ_PSS` (par défaut), `VW_PQ_PSS_HS`, `VW_MQB_PSS`, `SKODA_PQ_PSS` et
  `SKODA_MQB_PSS`. Le contenu du paquet est le même pour les cinq, mais il faut le préparer pour
  la bonne (voir « Conflit de variantes »).
- **Stations** : toute la bande FM, de 65 à 108 MHz, donc celles de tous les pays. Les touches AM
  restent d'origine.

## Comment ça marche

Le programme d'origine de l'écran (`/opt/hmi`) n'est pas modifié. Il est conservé tel quel et
démarré par un petit script qui lui ajoute une bibliothèque de 49 Ko. Quand une touche a un
logo, la bibliothèque remplace son image de fond par « fond + logo ». Les logos sont préparés
sur l'ordinateur par `outil_pc/rcdlogo.py`. Dans la suite, « rcdlogo » désigne ce que le projet
ajoute à l'autoradio.

## Deux modes

| | Mode fréquence (par défaut) | Mode station |
|---|---|---|
| Le logo dépend de | la fréquence affichée sur la touche | la station reçue sur cette fréquence, d'après son nom RDS |
| En secours | rien | la fréquence, si aucun nom n'est reçu |
| Dans une autre région | il faut une clé avec les fréquences de cette région | la même clé suit les stations |

Le mode se choisit en préparant la clé (`--mode station`). On en change ensuite avec une clé,
sans mise à jour.

**Quel mode choisir ?** En montagne, près d'une frontière ou partout où plusieurs stations se disputent
la même fréquence, gardez le mode fréquence. En mode station, un logo peut disparaître quand une autre
station prend le dessus, ou quand un signal faible déforme le nom RDS. Le mode station convient mieux là
où la réception est bonne, et si vous changez souvent de région.

**Pourquoi le nom RDS et pas le code PI ?** Le microcontrôleur de la radio décode le PI mais ne le
transmet jamais au programme de l'écran, qui ne reçoit que la fréquence et le nom RDS de chaque
station. L'ECC n'est pas lu. Obtenir le PI demanderait de modifier et de reflasher ce
microcontrôleur, sans retour en arrière assuré par clé USB : ce projet ne le fait pas. Le détail
est dans `RAPPORT_ANALYSE.md`, partie 12.

## Ce qu'il vous faut

- **Le firmware FR 5614** : `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar`. Gardez-le en `.tar`, sans le
  décompresser : l'outil le lit directement, et l'autoradio n'accepte que cette forme.
- **`std_plus_pss-6.5inch_VariantConflictByPass.tar`**, pour pouvoir réinstaller le firmware
  d'origine.
- **Vos logos** : une image par station, de préférence en PNG à fond transparent. Les logos radio de nombreux pays sont téléchargeables gratuitement sur Phonostar – VW (https://www.phonostar.de/vw/en/download). Pour accéder à la bibliothèque, saisissez la référence Volkswagen `5G0035846A` dans le champ de recherche.
- **Un ordinateur** avec Python 3.8 ou plus récent.
- **Une clé USB** formatée en FAT32 (voir « La clé USB »).

Ces deux `.tar` ne sont pas fournis, car le firmware appartient à Volkswagen. Ne les diffusez pas, pas
plus que les paquets et les fichiers `.bin` que l'outil en tire. Le logo de l'exemple, lui,
appartient à sa station.

Deux dossiers vont ensemble : celui-ci, et `RCD330` pour vos fichiers. Laissez-les côte à côte, les
commandes en dépendent, et ajoutez les deux `.tar` dans `RCD330` :

```text
dossier téléchargé/
├── gestionnaire_logos_RCD330/     ce dossier
│   ├── LISEZMOI.md                ce mode d'emploi
│   ├── README.md                  le même, en anglais
│   ├── outil_pc/rcdlogo.py        l'outil à lancer sur l'ordinateur
│   ├── appareil/                  ce que l'outil met dans les paquets, sources et tests
│   ├── RAPPORT_ANALYSE.md         analyse du firmware, choix techniques, tests, limites
│   └── analyse/                   scripts d'analyse du firmware, cités dans le rapport
└── RCD330/                        vos fichiers
    ├── logos/                     un logo d'exemple, à remplacer par les vôtres
    ├── std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar        (à ajouter)
    └── std_plus_pss-6.5inch_VariantConflictByPass.tar    (à ajouter)
```

Vous n'aurez à lancer que `outil_pc/rcdlogo.py`. Gardez `appareil/` à sa place : l'outil en a besoin.

## Les fichiers `.tar`

Un `.tar` est une mise à jour pour l'autoradio. Il s'utilise tel quel, sans le décompresser : on le
copie à la racine de la clé USB, **un seul à la fois**, puis on lance la mise à jour du logiciel dans
la voiture.

**Ceux de ce projet.** Vous n'en trouverez aucun dans ce dossier, et c'est normal : l'outil les
fabrique sur votre ordinateur, à partir de votre firmware. Pour mettre vos logos, seul le premier est
nécessaire :

| Fichier | Ce qu'il fait | Quand s'en servir |
|---|---|---|
| `std_plus_pss-6.5inch_RCDLOGO_installation.tar` | installe l'affichage des logos, avec vos logos | pour installer, réinstaller ou mettre à jour |
| `std_plus_pss-6.5inch_RCDLOGO_desinstallation.tar` | retire tout et remet le programme d'origine | pour revenir en arrière |
| `std_plus_pss-6.5inch_RCDLOGO_diagnostic.tar` | relève l'état de l'autoradio sur la clé, sans rien y modifier | en cas de problème |
| `std_plus_pss-6.5inch_RCDLOGO_sonde.tar` | numérote les touches de T1 à T15, à la place des logos | si les logos n'apparaissent pas |

La commande `preparer` écrit le premier directement sur la clé (voir « Installer »). Les trois autres
se demandent un par un, le jour où vous en avez besoin (voir « Revenir en arrière » et « Dépannage »).

**Ceux du firmware**, à vous procurer :

| Fichier | À quoi il sert |
|---|---|
| `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar` | sur l'ordinateur, l'outil y prend les images des touches ; sur la clé, il réinstalle le firmware d'origine |
| `std_plus_pss-6.5inch_VariantConflictByPass.tar` | à installer juste avant le précédent, que l'autoradio refuserait sinon |

**Les quatre dans un même dossier ?** La commande `paquets --sortie <dossier>` les fabrique d'un coup,
avec un `LISEZMOI_paquets.txt` qui dit à quoi sert chacun. Ceux-là ne contiennent aucune station : ils
sont les mêmes partout, et seule la variante de l'autoradio compte. Le paquet d'installation y est
donc sans logos. Ajoutez ensuite les vôtres avec une clé (voir « Changer les logos ensuite »).

## Préparer l'ordinateur (une fois)

### Sur Mac

1. **Ouvrir le Terminal** (Applications > Utilitaires > Terminal).
2. **Python** : taper `python3 --version`, puis Entrée.
   - Si macOS propose d'installer les « outils de développement en ligne de commande »,
     accepter : ils contiennent Python 3.9, qui suffit.
   - Si une version s'affiche, Python est déjà là. Il faut la 3.8 ou plus récente.
3. **Pillow**, la bibliothèque d'images : `python3 -m pip install --user pillow`. Si pip
   répond « externally-managed-environment » (Python installé par Homebrew), taper plutôt
   `brew install pillow`.
4. **Se placer dans ce dossier** : taper `cd` suivi d'une espace, glisser le dossier
   `gestionnaire_logos_RCD330` du Finder dans la fenêtre du Terminal, puis Entrée.

Au premier accès à une clé, macOS peut demander si le Terminal peut accéder aux fichiers d'un
volume amovible : accepter.

### Sous Windows

Installer Python depuis python.org ou le Microsoft Store. Puis, dans un terminal PowerShell
ouvert dans ce dossier (clic droit sur le dossier > « Ouvrir dans le Terminal ») :
`py -m pip install pillow`.

### Sous Linux

Comme sur Mac, avec `python3 outil_pc/rcdlogo.py`.

**Dans la suite**, chaque commande est donnée pour Mac puis pour Windows. La clé s'appelle
`RCD330` : `/Volumes/RCD330` sur Mac. Sous Windows, elle porte la lettre `E:`. Remplacez-les
par les vôtres.

## La clé USB

- **Un seul paquet `std_plus_pss-6.5inch….tar`.** L'autoradio cherche ces fichiers à la racine de
  la clé et un niveau en dessous, et n'en prend qu'un.
- **Format FAT32.** Sur Mac : Utilitaire de disque, menu Présentation > « Afficher tous les
  appareils », sélectionner la clé elle-même (la ligne du dessus, pas son volume), puis
  Effacer avec le nom `RCD330`, le format « MS-DOS (FAT) » et le schéma « Enregistrement de
  démarrage principal ». Sous Windows : clic droit sur la clé > Formater > FAT32. Évitez
  l'exFAT et les formats Mac (APFS, Mac OS étendu).
- **Le schéma compte.** Avec le schéma « Table de partition GUID », que le Mac propose par
  défaut, la clé commence par une petite partition « EFI », elle aussi en FAT. L'autoradio
  monte la première partition qui se laisse monter : il risquerait de prendre celle-là et de
  ne pas voir le paquet.
- **Fichiers cachés du Mac** (`._…`, `.Spotlight-V100`, `.fseventsd`) : sans effet. Un fichier
  supprimé dans le Finder part dans la corbeille de la clé, où l'autoradio ne le voit pas. Videz
  la corbeille pour récupérer la place.
- **Éjecter avant de retirer** : bouton ⏏ du Finder ou `diskutil eject /Volumes/RCD330` sur
  Mac, « Éjecter » sous Windows. Une clé arrachée peut garder des fichiers incomplets : le
  paquet d'installation le détecte et s'arrête.

## Préparer vos logos

Une même station change de fréquence d'une région à l'autre, et chaque pays a les siennes. C'est donc
vous qui dites quelle fréquence va avec quel logo, simplement par le nom de l'image.

1. **Relevez les fréquences** affichées sur les 15 touches de votre autoradio. Une photo de chacune des
   trois pages suffit.
2. **Mettez une image par station** dans `RCD330/logos`, et retirez celle de l'exemple.
3. **Nommez chaque image** avec la fréquence, puis le nom de la station, comme dans l'exemple :

   ```text
   98.0 Ma radio.png
   104.3 Autre radio.png
   ```

Il n'y a rien d'autre à remplir. Le logo suit la fréquence, quelle que soit la touche.

- La fréquence s'écrit comme sur la touche, avec sa décimale : `98.0` ou `98,0`.
- Une fréquence au pas de 50 kHz, par exemple 104.25, s'affiche « 104.2 » sur la touche : l'outil y
  rattache le logo et le signale.
- Une station que vous recevez sur deux fréquences demande deux copies de l'image, une par fréquence.
- L'outil lit les images PNG, JPEG, GIF, BMP, WebP et TIFF. Convertissez les autres, comme le SVG.

### Avec une liste

Une liste des stations, facultative, remplace le nom des images. Elle sert à donner les noms RDS du
mode station, ou à retrouver l'ordre de vos touches dans les aperçus. C'est un fichier `.txt` ou
`.rtf`, rangé avec les logos, avec une fiche par station :

```text
Tuile 1
Nom de la radio: Ma radio
Nom du fichier: ma_radio.png
Fréquence de la station: 98.0MHz
Nom RDS: MARADIO
```

`Tuile` est le numéro de la touche, de 1 à 15. `Nom RDS` ne sert qu'en mode station (voir « Mode
station »), où la fréquence devient facultative. Les autres lignes sont ignorées. L'outil lit aussi un
tableau `.csv` exporté d'Excel ou de Numbers, avec les colonnes `tuile`, `nom`, `frequence`, `logo` et,
si besoin, `rds`.

## Installer

1. **Préparer la clé**, en une commande :

   Mac :

   ```sh
   python3 outil_pc/rcdlogo.py preparer --firmware ../RCD330/std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar --logos ../RCD330/logos --sortie /Volumes/RCD330
   ```

   Windows :

   ```powershell
   py outil_pc\rcdlogo.py preparer --firmware "..\RCD330\std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar" --logos ..\RCD330\logos --sortie E:\
   ```

   La clé reçoit le paquet `std_plus_pss-6.5inch_RCDLOGO_installation.tar` et le dossier `RCDLOGO`,
   avec des aperçus des trois pages (`apercu_page1.png` à `apercu_page3.png`) et des trois états
   de chaque logo (`planche_etats.png`). Regardez-les avant d'aller plus loin.

   - `--firmware` ne sert qu'à la première fois : l'outil en tire les fonds de touche et la police
     VW, dans `outil_pc/ressources/`.
   - `--mode station` choisit le mode station.
   - `--variante` choisit une autre variante que `VW_PQ_PSS`.
   - `--disposition` place le logo dans la touche : `auto` (la plus grande des deux zones
     suivantes, par défaut), `gauche` (à gauche du numéro), `dessous` (sous le numéro, sur toute
     la largeur) ou `centre` (toute la zone, le numéro peut chevaucher le logo).

   S'il reste un autre paquet de mise à jour sur la clé, l'outil le nomme et s'arrête :
   retirez-le, puis recommencez.
2. **Éjecter la clé.** Dans la voiture, la brancher et lancer la mise à jour du logiciel, par le
   même menu que pour un firmware. L'autoradio « installe » puis redémarre. L'écran de mise à jour
   peut s'afficher dans une autre langue que l'interface : c'est sans importance.
3. **Lire `RCDLOGO_installation.txt`** sur la clé. L'écran annonce toujours une mise à jour
   réussie : seul ce fichier dit ce qui a été fait. Tout va bien s'il se termine ainsi :

   ```text
   => INSTALLATION TERMINÉE. Les logos se mettent en place au démarrage de la radio.
   ```

### Ce que le paquet vérifie avant d'installer

| Contrôle | Condition |
|---|---|
| commandes | celles dont les scripts ont besoin existent sur l'autoradio |
| HMI (programme de l'écran) | version 5614 exactement (taille et MD5), d'origine ou avec rcdlogo déjà installé |
| variante | celle de l'autoradio est celle du paquet |
| fichiers du paquet | tous présents et intacts (MD5) |
| bibliothèque | l'autoradio saura la charger |
| place sur `/` | environ 12 Mo, dont la place de réinstaller plus tard le firmware d'origine |
| place sur `/pss2` | la taille des logos, plus 2 Mo gardés libres |

Si une seule condition manque, ou ne peut pas être vérifiée, rien n'est installé et la mémoire de
l'autoradio n'est pas modifiée. Le compte rendu montre alors une ligne « ÉCHEC », suivie de ce
qu'il faut faire.

Le même paquet sert à installer, à réinstaller et à mettre à jour rcdlogo.

### Conflit de variantes

« Erreur : conflit de variantes » veut dire que l'autoradio a refusé le paquet avant d'y toucher :
rien n'a changé. Il compare sa variante à celle du paquet avant de lancer le moindre contrôle,
donc un même `.tar` ne peut pas convenir à toutes. Refaites la clé avec `--variante VW_PQ_PSS_HS`,
puis `SKODA_PQ_PSS`, `VW_MQB_PSS` et `SKODA_MQB_PSS`. Une variante erronée est toujours refusée de
cette façon, sans conséquence.

## Mode station

Le logo suit le nom RDS que la radio reçoit :

- **aucun nom reçu** : logo de la fréquence, en secours ;
- **nom d'une de vos stations** : son logo, sur n'importe quelle fréquence ;
- **autre nom, sur la fréquence d'une de vos stations** : le logo est retiré si cette station a déjà
  été reconnue par son nom, car c'en est donc une autre.

Un nom RDS tient en 8 caractères. Un nom de station aussi court est reconnu tel quel, et son image
peut même se passer de fréquence : `Ma radio.png`. Un nom plus long est appris après 30 s d'écoute de
la station sur sa fréquence. Vous pouvez aussi le donner, dans une liste (voir « Avec une liste »).
Pour une station nommée Grande Radio, qui s'annonce GRANDE ou GRDRADIO, ajoutez à sa fiche :

```text
Nom RDS: GRANDE, GRDRADIO
```

Plusieurs noms se séparent par une virgule. `GRANDE*` accepte tout nom qui commence par GRANDE.

Pour connaître les vrais noms, écoutez quelques stations, puis branchez une clé qui contient un
dossier `RCDLOGO` : `RCDLOGO/resultat.txt` donne les noms reçus et le logo choisi pour chacun.

```text
Noms RDS reçus
   98.00 MHz  MA RADIO  -> Ma radio
  104.30 MHz  GRDRADIO  -> Grande Radio
```

**Limites :**

- une station sans RDS, ou au nom RDS sans rapport avec celui que vous avez donné, garde le logo de
  sa fréquence ;
- deux stations différentes de même nom RDS ont le même logo ;
- une présélection jamais écoutée n'a de nom que lorsque la radio met à jour sa liste FM. À
  l'arrivée dans une autre région, une touche peut donc montrer un logo faux jusqu'à ce que la
  radio reçoive son nom ;
- certaines stations font défiler du texte à la place de leur nom. Un nom qui contredit le logo
  affiché ne compte qu'après 30 s sans changement.

## Changer les logos ensuite (sans mise à jour)

1. Changer les images dans `RCD330/logos` (voir « Préparer vos logos »).
2. Exporter sur la clé, en ajoutant `--mode station` pour ce mode : chaque export choisit le sien.

   Mac :

   ```sh
   python3 outil_pc/rcdlogo.py exporter --logos ../RCD330/logos --sortie /Volumes/RCD330
   ```

   Windows :

   ```powershell
   py outil_pc\rcdlogo.py exporter --logos ..\RCD330\logos --sortie E:\
   ```

3. Éjecter la clé et la brancher, autoradio allumé. L'import est automatique en quelques
   secondes : la bibliothèque vérifie chaque fichier avant de l'accepter, garde le jeu précédent
   et écrit dans `RCDLOGO/resultat.txt` ce qu'elle a fait. Les logos apparaissent au prochain
   affichage de l'écran radio, par exemple en passant sur MEDIA puis en revenant sur RADIO.

### Autres clés

Même forme que l'export : `python3 outil_pc/rcdlogo.py <commande> --sortie /Volumes/RCD330`
sur Mac, `py outil_pc\rcdlogo.py <commande> --sortie E:\` sous Windows.

| Commande | Effet sur l'autoradio |
|---|---|
| `effacer` | retire tous les logos ; le jeu actuel reste restaurable |
| `restaurer` | remet le jeu de logos précédent |
| `desactiver` | touches d'origine tout de suite, écran sans bibliothèque ensuite ; réactivation par le paquet d'installation |

Chaque export porte un identifiant unique. Une clé que l'autoradio vient d'importer n'est pas
réimportée : elle redonne seulement l'état dans `resultat.txt`.

### Plusieurs régions, en mode fréquence

Les fréquences ne valent que pour leur région : ailleurs, une même station émet sur une autre
fréquence, et une autre station peut occuper celle d'un de vos logos. Faites un dossier de logos par
région, par exemple `RCD330/logos_region_b`, et préparez une clé pour chacun, en nommant ce dossier :
`--logos ../RCD330/logos_region_b`. Brancher la clé de la région remplace les logos en quelques
secondes, sans mise à jour.

## Revenir en arrière

Du plus automatique au plus radical :

1. **Tout seul.** La bibliothèque ne se charge plus dans deux cas :
   - après un plantage de l'écran, dans la bibliothèque ou juste après l'affichage d'un
     logo : l'écran redémarre sans rcdlogo jusqu'à la réinstallation du paquet ;
   - après trois démarrages sans 30 s de fonctionnement : le démarrage suivant se fait sans
     bibliothèque.
2. **Clé « désactiver »** (voir « Autres clés »), branchée autoradio allumé : les touches
   d'origine reviennent tout de suite, et l'écran démarre ensuite sans bibliothèque. Ça marche
   sans ouvrir l'écran radio.
3. **Paquet de désinstallation.** Il remet le programme d'origine à sa place et supprime tout ce
   que rcdlogo a ajouté. Retirez le paquet d'installation de la clé, puis :

   Mac :

   ```sh
   python3 outil_pc/rcdlogo.py paquets --seulement desinstallation --sortie /Volumes/RCD330
   ```

   Windows :

   ```powershell
   py outil_pc\rcdlogo.py paquets --seulement desinstallation --sortie E:\
   ```

   Lancez ensuite la mise à jour dans la voiture. La clé reçoit `RCDLOGO_desinstallation.txt`, qui
   doit finir par « désinstallation : terminée ». Ajouter la même option `--variante` qu'à
   l'installation, s'il y en avait une.
4. **Réinstaller le firmware d'origine**, en deux mises à jour : d'abord
   `std_plus_pss-6.5inch_VariantConflictByPass.tar`, puis
   `std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar`, chacun seul sur la clé.
   - VariantConflictByPass est nécessaire : l'autoradio refuse, avec « conflit de
     variantes », un firmware de même version que celui installé.
   - Ça marche même avec rcdlogo installé : l'installation vérifie qu'il reste assez de
     place pour ce cas.
   - Comme toujours avec ce firmware, les réglages enregistrés de l'écran sont effacés.
   - Il restera `/opt/rcdlogo` (environ 10 Mo) et `/pss2/rcdlogo` : le paquet de désinstallation
     les supprime.

Les paquets rcdlogo, eux, n'ont pas besoin de VariantConflictByPass : ils portent une version
que l'autoradio accepte toujours, puis remettent en place son fichier de version.

Si une mise à jour s'interrompt (coupure, erreur), l'autoradio redémarre de lui-même en mode
mise à jour : on peut alors lui donner un autre paquet. Ne coupez pas le contact pendant une
mise à jour.

## Dépannage : diagnostic et sonde

Deux paquets servent à comprendre un problème. Retirez de la clé le paquet qui s'y trouve, puis
écrivez celui de diagnostic, ou la sonde en remplaçant `diagnostic` par `sonde` :

Mac :

```sh
python3 outil_pc/rcdlogo.py paquets --seulement diagnostic --sortie /Volumes/RCD330
```

Windows :

```powershell
py outil_pc\rcdlogo.py paquets --seulement diagnostic --sortie E:\
```

Lancez ensuite la mise à jour dans la voiture. Ajoutez la même option `--variante` qu'à
l'installation, s'il y en avait une.

- **Diagnostic** : relève l'état de l'autoradio sur la clé (dossier `RCDLOGO_diagnostic`, une
  quinzaine de Mo libres nécessaires), sans rien y modifier. Pour le lire :

  ```sh
  python3 outil_pc/rcdlogo.py diagnostic --cle /Volumes/RCD330
  ```

  La commande termine par « Rien ne s'oppose à l'installation », ou par « N'allez pas plus loin »
  avec la raison.
- **Sonde** : installe rcdlogo avec des touches numérotées au lieu des logos. La touche n° *k* doit
  montrer « T*k* », avec « normal » au repos, « appuyé » sous le doigt et « actif » pour la station
  en cours. Le paquet d'installation la remplace ensuite.

## Bon à savoir

- Chaque station prend environ 65 Ko (trois états) : 15 stations font environ 1 Mo. Un jeu
  est limité à 2 Mo, soit une trentaine de stations, et l'import refuse s'il ne reste pas
  2 Mo libres sur `/pss2`.
- Si `/pss2` était un jour reformaté par l'autoradio (réparation automatique au démarrage),
  les logos du paquet d'installation reviennent d'eux-mêmes. Rebranchez ensuite la dernière
  clé exportée.
- Le journal de la bibliothèque est dans `/pss2/rcdlogo/journal.txt`. Le paquet de diagnostic
  le recopie sur la clé.
- Un firmware décompressé sur Mac est abîmé : ses liens symboliques y deviennent des fichiers
  « XSym ». N'en refaites jamais un paquet, partez toujours du `.tar`.

## En cas de problème

| Symptôme | Ce qui se passe et quoi faire |
|---|---|
| Plusieurs fichiers `.tar`, lequel prendre ? | Pour installer : `std_plus_pss-6.5inch_RCDLOGO_installation.tar`, seul sur la clé. Voir « Les fichiers `.tar` ». |
| « Erreur : conflit de variantes » | Paquet refusé, rien n'a changé. Voir « Conflit de variantes ». |
| `RCDLOGO_installation.txt` montre un « ÉCHEC » | Rien n'a été modifié. La ligne suivante dit quoi faire. |
| Pas de `RCDLOGO_installation.txt` sur la clé | L'autoradio n'a pas lancé ce paquet : un autre `.tar` sur la clé, ou un refus affiché à l'écran. |
| L'autoradio ne voit pas le paquet | Un seul `.tar` à la racine, clé en FAT32 avec le schéma « Enregistrement de démarrage principal » (voir « La clé USB »). |
| L'écran redémarre ou se fige juste après l'affichage des logos | Le démarrage suivant se fait sans rcdlogo. Installer le paquet de désinstallation. |
| L'écran ne démarre plus | Couper et remettre le contact : après trois démarrages ratés, le suivant se fait sans bibliothèque. |
| Les logos n'apparaissent pas | Brancher une clé avec un dossier `RCDLOGO` et lire `resultat.txt`. Si « HMI 5614 reconnu : non », rcdlogo reste inactif. |
| Un seul logo manque | La fréquence au début du nom de son image est-elle celle de la touche ? |
| Mode station : un logo manque ou se trompe de station | Lire « Noms RDS reçus » dans `resultat.txt`, puis donner le nom RDS de la station (voir « Avec une liste »). |
| Import refusé | La raison est dans `resultat.txt` : fichier invalide, place, limite de 2 Mo… |
| « Aucun logo à préparer » | Le nom de chaque image doit commencer par la fréquence : `98.0 Ma radio.png`. |
| « Ce .tar n'est pas le firmware FR 5614 analysé » | Le fichier donné par `--firmware` n'est pas le FR 5614 attendu. |
| Mac : « Support introuvable : /Volumes/… » | La clé n'est pas branchée ou porte un autre nom : `ls /Volumes` affiche les noms. |
| Mac : « Operation not permitted » sur la clé | Réglages Système > Confidentialité et sécurité > Fichiers et dossiers : autoriser le Terminal sur les volumes amovibles. |
| Mac : « command not found: python3 » | Voir « Préparer l'ordinateur ». |

## Pour les développeurs

- **`appareil/`** contient les sources de la partie autoradio, la bibliothèque compilée
  (`bin/librcdlogo.so`), les scripts des paquets (`paquet/`) et les tests (`test/`).
- **Recompiler la bibliothèque.** Sous Linux : `python3 -m pip install ziglang`, puis
  `sh appareil/build.sh`.
- **Tests.** `sh appareil/test/tout_tester.sh <firmware extrait> <qemu-arm>` enchaîne tous les tests
  hors appareil, en une minute environ :
  - paquets des cinq variantes, face à une reproduction de la mise à jour de l'autoradio ;
  - autotest dans le vrai programme de l'écran sous qemu-arm ;
  - règles du mode station, lanceur, contrôle du binaire ;
  - outil PC : noms d'images, listes RTF, texte et CSV, cas propres au Mac, paquets.

  Ces tests demandent Linux, avec `qemu-user-static`, `bash`, `busybox` et `dash`, et le
  firmware extrait. Seul le test de l'outil PC, `appareil/test/tester_outil_pc.py`, ne demande que
  Python et Pillow. L'en-tête de chaque script donne son mode d'emploi.
