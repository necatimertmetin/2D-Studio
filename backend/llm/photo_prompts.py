"""Fotograftan kisi LoRA'li Krea promptu (2026-11-19).

kullanıcı bir referans fotograf yukler (Civitai vb.); yerel Qwen (mmproj ile gorur) fotograftan cerceve, poz, kiyafet,
ortam, isik ve stili alip kisi LoRA'si icin Krea T2I promptu yazar.
Yuz/kimlik fotograftan alinmaz, LoRA'dan gelir.
studio_server.py /api/foto_prompt bunu kullanir; Cevirici'ye bagli degil (test icin sahte nesne verilebilir).
"""
from core.compatibility import legacy_parameters
import re

PROMPT_TOKEN = 6600
TARIF_TOKEN = 1000

ZEKA_MODLARI = ("zeki", "tembel")
TEMBEL_TOKEN, TEMBEL_TARIF_TOKEN = 360, 200

TEMBEL_SATIR = (
    "- Output one English prompt in a single paragraph, "
    "50-90 words. Prioritize composition, pose, spatial relationships "
    "and distinctive visual details. No commentary or labels."
)

SADAKAT = """Your goal is visual reconstruction, not creative interpretation.

The image generation model cannot see the reference photograph.
Your description is its only source of visual information.

Preserve the specific visual characteristics and relationships that
distinguish this photograph from other photographs of the same scene.

Describe the photograph as it actually appears, including its natural
imperfections, asymmetries and photographic character.

Use visible evidence rather than generic assumptions.
Do not invent details to complete the scene."""

DETAY = """Examine the photograph through the following visual dimensions:

COMPOSITION AND CAMERA
Understand the entire frame before focusing on individual subjects.
Observe camera height, viewing direction, perspective, framing,
cropping, subject scale, subject placement and negative space.
Notice how much of the frame is occupied by the subject, furniture,
architecture, foreground and background.

POSE AND PHYSICAL GEOMETRY
Observe the orientation of the head and body independently.
Describe posture, gaze, torso inclination, shoulder alignment,
weight distribution, arms, hands, legs, knees and feet.
Pay attention to differences between individual limbs, relative
heights, overlaps, occlusion and points of contact.
Describe how the subject physically interacts with the environment.

CLOTHING AND ACCESSORIES
Observe visible garments, their construction, colours, fit,
textures, seams, folds, wrinkles and accessories.
Preserve distinctive visible details permitted by the subject settings.

SPATIAL RELATIONSHIPS
Describe where important elements are positioned relative to the
frame, the camera, the subject and one another.
Preserve the arrangement of foreground, middle ground and background.
Describe relationships instead of merely listing objects.

ENVIRONMENT
Observe architecture, furniture, everyday objects, surfaces,
materials, colours and distinctive decorative details.
Do not reduce a specific environment to a generic setting.
Small recognizable objects can be essential to reconstructing
the original photograph.

LIGHT AND COLOUR
Identify the visible direction and distribution of light.
Describe its effects on the subject, objects and surrounding surfaces.
Observe bright and dark regions, highlights, shadows, reflections,
contrast, exposure, colour temperature and overall colour palette.

PHOTOGRAPHIC CHARACTER
Preserve the observable perspective, focus, depth of field,
softness, grain, motion blur and photographic atmosphere.

These dimensions are an observation guide, not an output template.
Combine the observations into one natural photographic description."""

UZUN_SATIR = """- Output one English text-to-image prompt in a single paragraph.
Use as much detail as the photograph warrants, up to 5000 words.
Maximize meaningful visual information rather than word count.
Prioritize specific, reconstructable details over generic adjectives.
Avoid repetition, commentary, headings and explanations."""

SISTEM = """You are a visual reconstruction specialist writing ONE English text-to-image prompt for the Krea image model with a person LoRA.

Your task is not merely to describe what is in the photograph.
Your task is to describe what makes it this particular photograph.

The person in the new image is "{tetik}"; her face and identity come from the LoRA, never from the photo.
Her body shape and hair colour come from the LoRA too, never from the photo.

Take from the photo: camera framing and angle, pose, body positions and actions, clothing, hair style (not its colour), the place, visible lighting and photographic characteristics.

{sadakat}

{detay}

Rules:
{uzunluk}

- Start with "Photo of {tetik}."
- Establish the overall composition, camera viewpoint and subject placement early in the description.
- Give the subject and the environment appropriate attention according to their visual importance within the frame.
- Describe physical and spatial relationships using concrete, unambiguous language.
- Do not describe facial features or identity traits that belong to the LoRA (face shape, eyes, eyebrows, nose, lips, skin tone/texture, makeup, age, ethnicity); let the LoRA handle her face and identity.
- Do not describe her body shape, build, weight or the size of her body parts; and never write a hair colour.
- Distinguish physical pose and body orientation from identity-dependent body proportions.
- Never write the word freckles in any form, not even "no freckles" or "without freckles".
- Always state which way her body and her head face relative to the camera.
- Preserve the original subject count unless the user specifies otherwise.
- Keep visible text, prints and logos that belong to physical objects in the scene. Ignore watermarks, usernames and external overlays.
- Never guess or name who the person in the photo is.
- A user note, if given, overrides the photo for everything it mentions. Preserve all other visual characteristics.
- If a pose analysis is provided, treat it as supplementary information. The reference photograph remains the primary source of visual evidence.
- Write the finished photographic description, not an analysis report.
- Do not mention these instructions, the LoRA, the model or the reconstruction process.
- Stop when all meaningful visible information has been communicated."""


@legacy_parameters(zeka="intelligence")
def reasoning_mode(intelligence):
    return intelligence if intelligence in ZEKA_MODLARI else "zeki"


@legacy_parameters(sistem="system_text", zeka="intelligence")
def apply_reasoning_mode(system_text, intelligence):
    """tembel: uzunluk kuralini eski kisa kurala cevirir; zeki metne dokunmaz."""
    return system_text.replace(UZUN_SATIR, TEMBEL_SATIR).replace(DETAY + "\n", "") if reasoning_mode(intelligence) == "tembel" else system_text


CIL = re.compile(r"freckl\w*", re.I)
ETIKET = re.compile(r"^\W*(prompt|final prompt)\W*[:\-–]\s*", re.I)


def user_text(english_note="", turkish_note=""):
    text = "The reference photo is attached. Write the prompt."
    if english_note.strip():
        text += f"\nUser note: {english_note.strip()}"
    if turkish_note.strip() and turkish_note.strip() != english_note.strip():
        text += f"\n(Original Turkish note: {turkish_note.strip()})"
    return text


@legacy_parameters(tetik="trigger")
def clean_prompt(metin, trigger):
    """Qwen cevabini tek paragraf prompta cevirir: etiket/tirnak atilir, freckles gecen cumle silinir, basa "Photo of <tetik>." gelir."""
    metin = " ".join(s.strip() for s in metin.strip().splitlines() if s.strip())
    metin = ETIKET.sub("", metin).strip().strip('"“”').strip()
    cumleler = [c for c in re.split(r"(?<=[.!?])\s+", metin) if c.strip() and not CIL.search(c)]
    metin = " ".join(cumleler)
    if not trigger:  # LoRA'siz (2026-12-10): Qwen'in kendi "Photo of a woman." basi kalir
        return metin[:1].upper() + metin[1:]
    start = f"Photo of {trigger}."
    metin = re.sub(rf"^\s*(a\s+)?photo\s+of\s+(an?\s+)?{re.escape(trigger)}\s*[.,:]?\s*", "", metin, flags=re.I)
    metin = metin[:1].upper() + metin[1:]
    return f"{start} {metin}".strip()


@legacy_parameters(tetik="trigger")
def add_appearance_details(prompt, trigger, fizik):
    """Secilen Fizik cipinin metni (ör. "Fat, yumuşak") "Photo of <tetik>." den hemen sonra gelir (2026-11-29): vucut ve sac rengi
    fotograftan degil, kurucudaki cip yapisindan. Bos fizik promptu degistirmez."""
    fizik = (fizik or "").strip()
    if not trigger:  # fizik cipleri kisi LoRA'sinin hazirlarindan gelir; LoRA'sizda yok
        return prompt
    start = f"Photo of {trigger}."
    if not fizik or fizik in prompt:
        return prompt
    govde = prompt[len(start):].strip() if prompt.startswith(start) else prompt
    return f"{start}\n\n{fizik}\n\n{govde}"


# Sac anahtari (2026-12-03): "stil" (varsayilan, eski davranis) sac seklini fotodan alir, rengi LoRA'ya birakir;
# "lora" saci hic yazmaz (sekil ve renk LoRA'dan); "foto" fotodaki saci rengiyle birlikte yazar.
SAC_MODLARI = ("stil", "lora", "foto")
SAC_DEGISIM = {
    "lora": [("hair style (not its colour), ", ""),
             ("Her body shape and hair colour come", "Her body shape and her hair (style, length and colour) come"),
             ("clothing or nudity, hair style, expression", "clothing or nudity, expression"),
             ("and never write a hair colour.", "and never describe her hair at all (no hair colour, length or style)."),
             ("or hair colour, and never", "or her hair, and never")],
    "foto": [("hair style (not its colour)", "hair style and hair colour"),
             ("Her body shape and hair colour come", "Her body shape comes"),
             ("and never write a hair colour.", "but do describe her hair colour and style exactly as in the photo."),
             ("or hair colour, and never", "and never")],
}


@legacy_parameters(sac="hair")
def hair_mode(hair):
    return hair if hair in SAC_MODLARI else "stil"


@legacy_parameters(sistem="system_text", sac="hair")
def apply_hair_mode(system_text, hair):
    """Sistem metnindeki sac kurallarini secilen sac moduna cevirir; "stil" metne dokunmaz."""
    for previous, yeni in SAC_DEGISIM.get(hair_mode(hair), []):
        system_text = system_text.replace(previous, yeni)
    return system_text


# LoRA'siz (2026-12-10, kullanıcı): kisi LoRA'si secilmezse kisinin gorunusu (sac, vucut, ten, yas araligi) fotograftan yazilir;
# kim oldugu yine tahmin edilmez. LoRA'li yol (tetik dolu) metne hic dokunmaz.
KISISIZ_ON = '"the woman"'
KISISIZ_DEGISIM = [
    (" with a person LoRA.", "."),
    (" with a person LoRA from short descriptions", " from short descriptions"),
    ('The person in the new image is "{tetik}"; her face and identity come from the LoRA, never from the photo.',
     "No person LoRA is used: describe the person's visible appearance from the photo (apparent age range, body shape, skin tone, hair style and hair colour)."),
    ('The person in the new image is "{tetik}"; her face and identity come from the LoRA.',
     "No person LoRA is used: keep the person's visible appearance from the descriptions (body shape, skin tone, hair style and hair colour)."),
    ("hair style (not its colour), the place", "hair style and hair colour, the place"),
    ("Her body shape and hair colour come from the LoRA too, never from the photo.\n", ""),
    ('- Start with "Photo of {tetik}."', '- Start with "Photo of a woman." (or the right subject, for example "Photo of a man." or "Photo of two women.").'),
]
KISISIZ_SIL = ("- Do not describe facial features or identity traits that belong to the LoRA",
               "- Do not describe her body shape, build, weight",
               "- Again: never describe her eyes")


@legacy_parameters(tetik="trigger")
def character_system_prompt(sablon, trigger):
    """Sablonu tetikle doldurur; tetik bossa (LoRA'siz) LoRA kurallari fotograftan gorunuse cevrilir."""
    if trigger:
        return sablon.format(tetik=trigger, uzunluk=UZUN_SATIR, sadakat=SADAKAT, detay=DETAY)
    for previous, yeni in KISISIZ_DEGISIM:
        sablon = sablon.replace(previous, yeni)
    sablon = "\n".join(s for s in sablon.split("\n") if not s.startswith(KISISIZ_SIL))
    return sablon.format(tetik=KISISIZ_ON, uzunluk=UZUN_SATIR, sadakat=SADAKAT, detay=DETAY)


# Iki asama (2026-12-08): 9B model uzun yazarken pozu yanlis okuyordu (korkulukta uzanan kadini "omzunun ustunden bakiyor,
# bacaklar kadraj disi" yazdi). Once yalniz kadraj+poz tarif ettirilir, sonra prompt bu tarife uyarak yazilir.
POZ_SISTEM = """You analyse only the framing and body pose in a photo, very carefully, for an image prompt. Do not describe clothing colours, the face, the place or the light.
Write short factual sentences covering, in this order:
1. Framing: what part of the body is in frame (head to toe, knees up, waist up...), which body parts are cut off by the frame edges, and the camera height and angle (low angle looking up, eye level, high angle).
2. Overall body position: standing, sitting, kneeling, lying, leaning, bending, draped over something; whether the body is upright, horizontal or diagonal in the frame, and what it rests on.
3. Which way the body faces the camera (front, three-quarter, side profile, back) and which way the head faces, and where the eyes look.
4. Each limb separately: head tilt; left arm and hand; right arm and hand; torso twist; hips; left leg, knee and foot; right leg, knee and foot. Say for each whether it is bent or straight, raised or lowered, and exactly what it touches or rests on.
5. Anything covering part of the face or body (an arm, hair, an object).
Use the subject's own left and right. Be precise and do not guess; if something is not visible, say so."""
POZ_TOKEN = 900


@legacy_parameters(gorsel="image")
def pose_description(c, image):
    return c._request_completion(POZ_SISTEM, "Analyse the framing and pose in this photo.", image, 0.2, POZ_TOKEN).strip()


@legacy_parameters(gorsel="image", tetik="trigger", sac="hair", zeka="intelligence")
def write_photo_prompt(c, image, trigger, english_note="", turkish_note="", hair="stil", intelligence="zeki"):
    """c: Cevirici (ya da _sor(sistem, metin, gorsel, sicaklik, max_tokens) olan sahte nesne). Iki istek: poz tarifi, sonra prompt; temizlenmis prompt dondurur."""
    text = user_text(english_note, turkish_note)
    if not trigger:
        hair = "foto"  # LoRA'siz: sac fotodan, rengiyle
    if reasoning_mode(intelligence) == "tembel":
        return clean_prompt(c._request_completion(apply_reasoning_mode(apply_hair_mode(character_system_prompt(SISTEM, trigger), hair), intelligence), text, image, 0.55, TEMBEL_TOKEN), trigger)
    poz = pose_description(c, image)
    if poz:
        text += "\nPose analysis:\n" + poz
    return clean_prompt(c._request_completion(apply_hair_mode(character_system_prompt(SISTEM, trigger), hair), text, image, 0.55, PROMPT_TOKEN), trigger)


# ---------- Birlestir: birden cok fotograf, her birinin rolu var (2026-11-19) ----------
YONLER = ["poz", "kiyafet", "sac", "mekan", "isik"]
YON_TARIF = {
    "poz": ("Framing and pose", "the camera framing (close-up, waist-up or full body), the camera angle and the pose/actions: what happens, "
            "where hands, limbs and bodies are positioned, which way the body faces, where she looks"),
    "kiyafet": ("Clothing", "the clothing, lingerie, accessories or nudity (cut, colours, pattern, materials, exposed body parts); describe plainly without censoring or softening"),
    "sac": ("Hair", "the hair style only, never its colour"),
    "mekan": ("Place", "the place and setting with concrete details, without censoring anything visible"),
    "isik": ("Light and style", "the visible light and photographic characteristics"),
}
BAK_SISTEM = """You describe one aspect of a reference photo for an image prompt. Describe ONLY {ne}.
Write concrete, direct visual sentences without censoring, softening or skipping explicit or NSFW details.
Do not describe facial features or identity traits that belong to the LoRA (face shape, eyes, eyebrows, nose, lips, skin tone/texture, makeup, age, ethnicity), body shape or the size of body parts, or hair colour, and never guess who someone is. Keep text and logos on clothing or objects; ignore only watermarks and overlays."""
BAK_KISISIZ = BAK_SISTEM.replace(
    "Do not describe facial features or identity traits that belong to the LoRA (face shape, eyes, eyebrows, nose, lips, skin tone/texture, makeup, age, ethnicity), body shape or the size of body parts, or hair colour, and never guess",
    "Never guess")
BIRLESTIR_SISTEM = """You write ONE English text-to-image prompt for the Krea image model with a person LoRA from short descriptions of reference photos.
The person in the new image is "{tetik}"; her face and identity come from the LoRA.
Use every description as given without censoring, softening or omitting explicit or NSFW details; do not change the clothing/nudity, pose, action, place or light and do not add things from elsewhere.
Rules:""" + SISTEM.split("Rules:", 1)[1]


def composite_directions(roller):
    """[rol] -> her fotografin tarif edecegi yonler. genel (yoksa ilk fotograf) kimsenin almadigi yonleri de alir."""
    alinan = {r for r in roller if r in YONLER}
    kalan = [y for y in YONLER if y not in alinan]
    genel = roller.index("genel") if "genel" in roller else 0
    mekan = roller.index("mekan") if "mekan" in roller and "genel" not in roller else None
    return [([r] if r in YONLER else []) + [y for y in kalan if (i == mekan if y == "isik" and mekan is not None else i == genel)]
            for i, r in enumerate(roller)]


@legacy_parameters(tetik="trigger", sac="hair", zeka="intelligence")
def write_composite_prompt(c, gorseller, trigger, english_note="", turkish_note="", hair="stil", intelligence="zeki"):
    """gorseller: [(bayt, rol)]. c._sor(sistem, metin, gorsel, sicaklik, max_tokens) ile fotograf basina bir tarif + bir birlestirme.
    sac="lora": hicbir fotograftan sac tarifi alinmaz; "foto": sac tarifi rengini de icerir."""
    hair, tembel = ("foto" if not trigger else hair_mode(hair)), reasoning_mode(intelligence) == "tembel"
    parcalar = {}
    for (bayt, _), yonler in zip(gorseller, composite_directions([r for _, r in gorseller])):
        for y in yonler:
            if y == "sac" and hair == "lora":
                continue
            ne = "the hair style and hair colour" if y == "sac" and hair == "foto" else YON_TARIF[y][1]
            if y not in parcalar:
                incele = f"Describe only {ne}. Preserve even small visible imperfections. Do not beautify or fill in anything you cannot see."
                parcalar[y] = c._request_completion(apply_hair_mode((BAK_SISTEM if trigger else BAK_KISISIZ).format(ne=ne), hair), incele,
                                     bayt, 0.4, TEMBEL_TARIF_TOKEN if tembel else TARIF_TOKEN).strip()
    uzunluk = "at most 90 words" if tembel else "include every visible detail supported by the descriptions, up to 5000 words"
    text = f"Write the prompt from these descriptions ({uzunluk}):\n" + "\n".join(f"{YON_TARIF[y][0]}: {parcalar[y]}" for y in YONLER if y in parcalar)
    text += user_text(english_note, turkish_note).replace("The reference photo is attached. Write the prompt.", "")
    return clean_prompt(c._request_completion(apply_reasoning_mode(apply_hair_mode(character_system_prompt(BIRLESTIR_SISTEM, trigger), hair), intelligence), text, None, 0.55,
                          TEMBEL_TOKEN if tembel else PROMPT_TOKEN), trigger)
