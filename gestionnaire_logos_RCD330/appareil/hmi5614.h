/* Généré par gen_hmi5614.py à partir de /opt/hmi (logiciel 5614). Ne pas modifier. */
#ifndef HMI5614_H
#define HMI5614_H

#define HMI_EXE_SIZE        9871535u
#define HMI_EXE_MD5         "e42c2c8a96603b5d853a73791b263f2f"
#define HMI_VT_SLOT_STR     0x009184e0u  /* vtable VTunerPresetsBar + 4*62 */
#define HMI_VT_SLOT_ID      0x009184e4u  /* vtable VTunerPresetsBar + 4*63 */
#define HMI_FN_SETTEXT_STR  0x002fe344u
#define HMI_FN_SETTEXT_ID   0x002fe434u
#define HMI_VT_SLOT_MSG     0x003fe09cu  /* vtable VAMFMProxy + 4*3, mode station */
#define HMI_FN_VMF_MSG      0x000ae778u
#define HMI_IMG_TABLE       0x0069b5dcu

/* Chemins d'origine des fonds de tuile : normal (n), appuyé (p), actif (a). */
static const uintptr_t hmi_path_addr[3] = {0x008d2ad0u, 0x008d2b38u, 0x008d2bd4u};
static const char *const hmi_path_text[3] = {
    "gresfiles/img_btn_tuner_main_preset_01_n_bg_ovg.bin",
    "gresfiles/img_btn_tuner_main_preset_01_p_bg_ovg.bin",
    "gresfiles/img_btn_tuner_main_preset_01_a_bg_ovg.bin",
};
static const uint16_t hmi_state_w[3] = {148, 148, 172};
static const uint16_t hmi_state_h[3] = {186, 186, 207};
static const uint32_t hmi_state_size[3] = {8409, 8174, 8493};

/* Enregistrements d'image des 15 tuiles : {n_bg, p_bg, a_bg}. */
static const uint16_t hmi_tile_rec[15][3] = {
    {30294, 30296, 30315},
    {30298, 30300, 30318},
    {30302, 30304, 30321},
    {30306, 30308, 30324},
    {30310, 30312, 30327},
    {30329, 30331, 30350},
    {30333, 30335, 30353},
    {30337, 30339, 30356},
    {30341, 30343, 30359},
    {30345, 30347, 30362},
    {30364, 30366, 30385},
    {30368, 30370, 30388},
    {30372, 30374, 30391},
    {30376, 30378, 30394},
    {30380, 30382, 30397},
};

/* Autotest seulement : chargeur d'images du HMI et entrées GOT des fonctions GL
 * qu'il appelle (remplacées sous qemu pour capturer les pixels décodés). */
#define HMI_FN_LOAD_TEXTURE 0x00325afcu
static const struct { const char *name; uintptr_t got; } hmi_gl_got[] = {
    {"glActiveTexture", 0x00966580u},
    {"glPixelStorei", 0x00966794u},
    {"glGenTextures", 0x009663d8u},
    {"glEnable", 0x00966494u},
    {"glBindTexture", 0x0096691cu},
    {"glTexImage2D", 0x00966868u},
    {"glTexParameteri", 0x009665f0u},
    {"glDeleteTextures", 0x00966810u},
};

#define HMI_SIG_LEN 16
static const struct { uintptr_t addr; uint8_t bytes[HMI_SIG_LEN]; } hmi_code_sig[] = {
    {0x0012349cu, {0xf0, 0x4f, 0x2d, 0xe9, 0x94, 0xd0, 0x4d, 0xe2, 0x00, 0x80, 0xa0, 0xe1, 0x0d, 0xcd, 0xfc, 0xeb}}, /* VTunerMainPage::UpdatePresetsInfo */
    {0x002fe344u, {0xf0, 0x41, 0x2d, 0xe9, 0x00, 0x50, 0xa0, 0xe1, 0x5c, 0x00, 0x90, 0xe5, 0x18, 0xd0, 0x4d, 0xe2}}, /* VTunerPresetsBar::SetText(QString) */
    {0x002fe434u, {0xf0, 0x40, 0x2d, 0xe9, 0x5c, 0x30, 0x90, 0xe5, 0x1c, 0xd0, 0x4d, 0xe2, 0x00, 0x00, 0x53, 0xe3}}, /* VTunerPresetsBar::SetText(id) */
    {0x00325afcu, {0xf0, 0x4f, 0x2d, 0xe9, 0x44, 0xd0, 0x4d, 0xe2, 0x68, 0x40, 0x9d, 0xe5, 0x00, 0x50, 0xa0, 0xe1}}, /* LoadTexture */
    {0x00326104u, {0xf0, 0x40, 0x2d, 0xe9, 0xd8, 0x30, 0x9f, 0xe5, 0x0c, 0xd0, 0x4d, 0xe2, 0x64, 0x60, 0xa0, 0xe3}}, /* TextureCacheSlot */
    {0x000ae778u, {0xf0, 0x4f, 0x2d, 0xe9, 0x00, 0x70, 0x53, 0xe2, 0x84, 0xd0, 0x4d, 0xe2, 0x00, 0xa0, 0xa0, 0xe1}}, /* VAMFMProxy::RecieveVmfMsg */
    {0x000604a4u, {0x04, 0xe0, 0x2d, 0xe5, 0x00, 0x30, 0x51, 0xe2, 0x0c, 0xd0, 0x4d, 0xe2, 0x02, 0x00, 0x00, 0x0a}}, /* VBaseProxy::v2 (appel de RecieveVmfMsg) */
};

#endif
