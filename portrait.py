"""What the AI Influencer and photo Face Swap pages send, turned into an image request.

The pages send option ids and photo links, never words: the prompt is built here and runs directly on RITA Engine.
"""

from __future__ import annotations

PORTRAIT_MODELS = {
    'nano-banana-pro': 'Nano Banana Pro',
    'nano-banana-3': 'Nano Banana 3',
    'nano-banana-2-1': 'Nano Banana 2.1',
    'gpt-image-2.6-flare-text-to-image': 'GPT Image 2.6 Flare',
    'gpt-image-2.6-sunburst-text-to-image': 'GPT Image 2.6 Sunburst',
}

TOOLS = {'face_swap_image': 'face_swap_image', 'ai_influencer': 'ai_influencer'}

OPTIONS = {'type': {'average': 'natural, everyday good looks',
          'bold': 'a striking, distinctive look with strong features',
          'extreme': 'an exaggerated, highly unusual, larger-than-life look that is still a believable real person'},
 'gender': {'woman': 'a woman',
            'man': 'a man',
            'transman': 'a trans man',
            'transwoman': 'a trans woman',
            'nonbinary': 'a non-binary person',
            'androgynous': 'a person with an androgynous look',
            'genderfluid': 'a genderfluid person',
            'agender': 'an agender person'},
 'ethnicity': {'african': 'African',
               'asian': 'East Asian',
               'european': 'European',
               'indian': 'South Asian (Indian)',
               'middleeastern': 'Middle Eastern',
               'mixed': 'mixed heritage',
               'southeastasian': 'Southeast Asian',
               'pacific': 'Pacific Islander',
               'indigenous': 'Indigenous American'},
 'age': {'young': 'in their mid-twenties',
         'adult': 'in their late twenties',
         'thirties': 'in their thirties',
         'mature': 'in their fifties',
         'senior': 'in their late sixties'},
 'skin': {'porcelain': 'very fair porcelain skin',
          'fair': 'fair skin',
          'light': 'light skin',
          'beige': 'light beige skin',
          'olive': 'olive skin',
          'tan': 'light tan skin',
          'golden': 'golden tan skin',
          'bronze': 'medium bronze skin',
          'brown': 'medium-brown skin',
          'deep': 'deep brown skin',
          'espresso': 'very deep brown skin',
          'ebony': 'very dark skin'},
 'build': {'slim': 'slim',
           'athletic': 'athletic and toned',
           'muscular': 'muscular',
           'curvy': 'curvy',
           'heavy': 'heavyset',
           'ultramuscular': "extremely muscular, with a bodybuilder's physique",
           'petite': 'petite',
           'hourglass': 'an hourglass figure',
           'stocky': 'stocky',
           'lanky': 'tall and lanky'},
 'height': {'veryshort': 'very short',
            'short': 'short',
            'average': 'of average height',
            'tall': 'tall',
            'verytall': 'very tall'},
 'proportions': {'longlimbs': 'long limbs',
                 'shortlegs': 'short legs',
                 'broadshoulders': 'broad shoulders',
                 'tinywaist': 'a tiny waist',
                 'eggbody': 'an egg-shaped body',
                 'longtorso': 'a long torso',
                 'narrowshoulders': 'narrow shoulders',
                 'bighead': 'a big head compared with the body'},
 'headshape': {'standard': 'a standard head shape',
               'long': 'a long face',
               'tiny': 'a small head',
               'highforehead': 'a high forehead',
               'round': 'a round face',
               'square': 'a square face with a strong jaw',
               'heart': 'a heart-shaped face',
               'diamond': 'a diamond-shaped face',
               'triangle': 'a triangular face with a wide jaw',
               'vline': 'a V-line face with a slim pointed chin',
               'wide': 'a wide face',
               'egghead': 'an egg-shaped head'},
 'neck': {'standard': 'a standard neck',
          'column': 'a thick, muscular, column-like neck',
          'long': 'a long neck',
          'short': 'a short neck',
          'slender': 'a slender neck',
          'adamsapple': "a prominent Adam's apple"},
 'eyeshape': {'almond': 'almond-shaped eyes',
              'round': 'round eyes',
              'monolid': 'monolid eyes',
              'closeset': 'close-set eyes',
              'wideset': 'wide-set eyes',
              'uneven': 'slightly uneven, asymmetrical eyes',
              'large': 'large eyes',
              'huge': 'huge, doll-like oversized eyes',
              'hooded': 'hooded eyes',
              'upturned': 'upturned eyes',
              'downturned': 'downturned eyes',
              'cateye': 'cat-eye shaped eyes',
              'deepset': 'deep-set eyes',
              'doe': 'doe eyes',
              'doublelid': 'double eyelids',
              'narrow': 'narrow eyes',
              'sleepy': 'sleepy, heavy-lidded eyes'},
 'eyecolor': {'black': 'black',
              'darkBrown': 'dark brown',
              'brown': 'brown',
              'hazel': 'hazel',
              'green': 'green',
              'greyGreen': 'grey-green',
              'blue': 'blue',
              'deepBlue': 'deep blue',
              'iceBlue': 'ice blue',
              'amber': 'amber',
              'grey': 'grey',
              'violet': 'violet'},
 'features': {'freckles': 'freckles across the nose and cheeks',
              'dimples': 'dimples',
              'eyeBags': 'heavy eye bags',
              'blush': 'rosy blushed cheeks',
              'cheekbones': 'high cheekbones',
              'fullLips': 'full lips',
              'thickBrows': 'thick eyebrows',
              'beautyMark': 'a beauty mark on the cheek',
              'buttonNose': 'a button nose',
              'pointyNose': 'a pointy nose',
              'poutyLips': 'pouty lips',
              'wideMouth': 'a wide mouth',
              'thinBrows': 'thin, high-arched eyebrows',
              'gapTeeth': 'a gap between the front teeth',
              'potatoNose': 'a large round potato nose',
              'tinyNose': 'a tiny nose',
              'pursedMouth': 'a tiny pursed mouth',
              'unibrow': 'a unibrow',
              'brushBrows': 'brushed-up brush brows',
              'jugEars': 'jug ears that stick out',
              'unevenEars': 'uneven ears',
              'buckTeeth': 'buck teeth',
              'pointyChin': 'a pointy chin',
              'weakChin': 'a weak, receding chin',
              'bigForehead': 'a big forehead',
              'wingedEyeliner': 'winged eyeliner',
              'aegyoSal': 'aegyo-sal (soft fullness under the eyes)',
              'glossyLips': 'glossy lips',
              'straightBrows': 'straight eyebrows',
              'archedBrows': 'high arched eyebrows',
              'aquilineNose': 'an aquiline nose',
              'upturnedNose': 'an upturned nose',
              'cleftChin': 'a cleft chin',
              'hollowCheeks': 'hollow cheeks',
              'laughLines': 'laugh lines',
              'smallEars': 'small ears',
              'snaggletooth': 'a snaggletooth',
              'widowsPeak': "a widow's peak hairline"},
 'facialhair': {'clean': 'clean-shaven',
                'stubble': 'light stubble',
                'fullBeard': 'a full beard',
                'goatee': 'a goatee',
                'moustache': 'a moustache',
                'pencil': 'a thin pencil moustache',
                'pushBroom': 'a push-broom moustache',
                'braided': 'a braided beard',
                'chinStrap': 'a chin-strap beard',
                'vanDyke': 'a Van Dyke beard',
                'handlebar': 'a handlebar moustache',
                'muttonChops': 'mutton chops'},
 'hair': {'bob': 'a chin-length bob',
          'bald': 'a shaved bald head',
          'buzz': 'a buzz cut',
          'bowl': 'a bowl cut',
          'mullet': 'a modern mullet',
          'braids': 'long box braids',
          'pigtails': 'pigtails',
          'afro': 'an afro',
          'mohawk': 'a mohawk',
          'volumewaves': 'long voluminous waves',
          'beehive': 'a tall beehive',
          'perm': 'a short curly perm',
          'long': 'long hair',
          'short': 'short hair',
          'horns': 'hair styled into two horn shapes rising from the head',
          'softserve': 'hair swirled up into a tall soft-serve ice-cream shaped top knot',
          'curlsphere': 'a perfectly round sphere of tight curls',
          'mouseear': 'two round hair puffs on top of the head like mouse ears',
          'wings': 'hair styled out into two large wing shapes on either side of the head',
          'hedgehog': 'spiky hedgehog-style hair',
          'sidetufts': 'a bald top with tufts of hair at the sides',
          'stairs': 'a bob cut in stair-step layers',
          'shelfbob': 'a bob with a flat, shelf-like flared edge',
          'corkscrews': 'long corkscrew curls',
          'sidecoil': 'a coiled bun at the side of the head',
          'mushroom': 'a mushroom cut',
          'butterfly': 'a long butterfly layered cut',
          'wolf': 'a wolf cut',
          'hime': 'a hime cut with long straight hair, straight bangs and cheek-length sidelocks',
          'curtain': 'curtain bangs',
          'pixie': 'a pixie cut',
          'spacebuns': 'space buns',
          'locs': 'dreadlocks',
          'topknot': 'a top knot',
          'halfup': 'a half-up hairstyle with long wavy hair',
          'shag': 'a layered shag',
          'cornrows': 'cornrows',
          'slick': 'slicked-back hair',
          'ponytail': 'a high ponytail'},
 'color': {'black': 'black',
           'darkbrown': 'dark brown',
           'brown': 'medium brown',
           'ginger': 'ginger orange',
           'red': 'vivid red',
           'blonde': 'golden blonde',
           'platinum': 'platinum blonde',
           'grey': 'silver grey',
           'white': 'white',
           'pink': 'pastel pink',
           'lavender': 'lavender',
           'blue': 'blue',
           'green': 'forest green',
           'caramel': 'caramel brown',
           'ashbrown': 'ash brown',
           'honey': 'honey blonde',
           'burgundy': 'burgundy',
           'peach': 'rose-gold peach',
           'teal': 'teal',
           'purple': 'deep purple'},
 'distinctive': {'oddEyes': 'odd eyes of two different colours',
                 'faceTattoo': 'a small face tattoo',
                 'piercing': 'a facial piercing',
                 'earPiercing': 'multiple ear piercings',
                 'browSlits': 'slits shaved into an eyebrow',
                 'bleached': 'bleached eyebrows',
                 'braces': 'dental braces',
                 'browScar': 'a scar through an eyebrow',
                 'faceGems': 'gems stuck on the face',
                 'bigLashes': 'big dramatic lashes',
                 'noBrows': 'no eyebrows',
                 'goldGrill': 'a gold grill on the teeth',
                 'elfEars': 'pointed elf ears',
                 'noseTape': 'tape across the nose',
                 'noseStud': 'a nose stud',
                 'lipRing': 'a lip ring',
                 'browPiercing': 'an eyebrow piercing',
                 'neckTattoo': 'a neck tattoo',
                 'birthmark': 'a birthmark',
                 'glitterFreckles': 'glitter freckles',
                 'longNails': 'long manicured nails'},
 'accessories': {'none': 'no accessories',
                 'glasses': 'glasses',
                 'headphones': 'headphones',
                 'jewelry': 'jewelry',
                 'hat': 'a hat',
                 'bag': 'a bag',
                 'hoopEarrings': 'hoop earrings',
                 'sunglasses': 'sunglasses',
                 'choker': 'a choker'},
 'style': {'retro': 'retro 1970s',
           'sporty': 'sporty athleisure',
           'y2k': 'Y2K',
           'theatre': 'a theatrical period costume with a cape',
           'goth': 'gothic',
           'suits': 'a tailored suit',
           'street': 'streetwear',
           'casual': 'relaxed casual',
           'preppy': 'preppy',
           'grunge': 'grunge',
           'boho': 'bohemian',
           'glam': 'glamorous'}}

MULTI = ('features', 'distinctive', 'accessories')

MAX_MULTI = 3
EXCLUSIVE = 'none'

CONFLICTS = [({'build': ['heavy'], 'height': ['tall', 'verytall']}, "A heavy build doesn't go with a tall height."),
 ({'build': ['heavy', 'ultramuscular', 'stocky'], 'proportions': ['longlimbs', 'shortlegs']},
  "A bulky build doesn't go with long limbs or short legs.")]

SENTENCE = {'ethnicity': 'Ethnic background: {}.',
 'age': 'Age: {}.',
 'skin': 'Skin tone: {}.',
 'height': 'Height: {}.',
 'proportions': 'Body proportions: {}.',
 'headshape': 'Head shape: {}.',
 'neck': 'Neck: {}.',
 'eyeshape': 'Eye shape: {}.',
 'eyecolor': 'Eye colour: {}.',
 'features': 'Facial features: {}.',
 'facialhair': 'Facial hair: {}.',
 'distinctive': 'Distinctive details: {}.',
 'accessories': 'Accessories: {}.',
 'type': 'Overall look: {}.',
 'build': 'Body build: {}.',
 'hair': 'Hairstyle: {}.',
 'color': 'Hair colour: {}.',
 'style': 'Clothing style: {}.'}

SHEET = (
    'A photorealistic character reference sheet of one fashion influencer who is clearly an adult over 21. Four views of the same person side by side on a plain light grey studio background, left to right: full body from the front, full body three-quarter view, full body side profile, and a large head-and-shoulders close-up. Identical face, hair and outfit in every view. Fully clothed, soft even studio light, natural skin texture. No text, labels, logos or watermarks.'
)
FROM_PHOTO = (
    'Image 1 is a photo of the person to use: keep their face clearly recognisable in every view. Whatever is not specified here follows the photo.'
)
DEFAULT_MODEL = 'nano-banana-3'

FACE_SWAP_PROMPT = ('Image 1 is the target photo. Image 2 shows the face to use. Replace the face of the main person in image 1 with '
 'the face of the person in image 2, so they are clearly recognisable as the person in image 2. Keep everything else '
 'in image 1 unchanged: pose, head angle, expression, hairstyle, hair colour, clothing, hands, objects, background, '
 'lighting, colour grading and framing. Do not copy glasses, hair, clothing or background from image 2. Blend the '
 'face to the lighting and skin shading of image 1 so the result looks like one real photograph. Return only the '
 'edited image 1.')

OPENAI_SIZES = ((1024, 1024), (1024, 1536), (1536, 1024))
GEMINI_RATIOS = ['16:9', '1:1', '21:9', '2:3', '3:2', '3:4', '4:3', '4:5', '5:4', '9:16']


def link_ok(url) -> bool:
    """A web link, or one of this app's own /files/ links (they are made public before the request leaves)."""
    return isinstance(url, str) and url.startswith(("https://", "http://", "/files/"))


def build_prompt(choices: dict, has_photo: bool) -> str:
    parts = [SHEET]
    if has_photo:
        parts.append(FROM_PHOTO)
    if choices.get("gender"):
        parts.append(f"The influencer is {OPTIONS['gender'][choices['gender']]}.")
    for group, text in SENTENCE.items():
        picked = choices.get(group)
        if picked:
            picked = picked if isinstance(picked, list) else [picked]
            parts.append(text.format(", ".join(OPTIONS[group][v] for v in picked)))
    return " ".join(parts)


def conflict(choices: dict) -> str:
    for rule, message in CONFLICTS:
        if all(choices.get(group) in options for group, options in rule.items()):
            return message
    return ""


def sheet_shape(model: str) -> dict:
    if model.startswith("gpt-image"):
        return {"quality": "medium", "size": "1536x1024"}
    return {"resolution": "1K", "aspect_ratio": "16:9"}


def swap_shape(model: str, width, height) -> dict:
    """Request fields that keep the result close to the target photo's shape."""
    try:
        want = float(width) / float(height)
        assert want > 0
    except (TypeError, ValueError, ZeroDivisionError, AssertionError):
        want = None
    if model.startswith("gpt-image"):
        out = {"quality": "medium"}
        if want:
            w, h = min(OPENAI_SIZES, key=lambda s: abs(s[0] / s[1] - want))
            out["size"] = f"{w}x{h}"
        return out
    out = {"resolution": "1K"}
    if want:
        def off(ratio: str) -> float:
            a, b = ratio.split(":")
            return abs(int(a) / int(b) - want)
        out["aspect_ratio"] = min(GEMINI_RATIOS, key=off)
    return out


def influencer_request(sent: dict):
    """The image request for an AI Influencer submission, or the message to refuse it with."""
    model = sent.get("model")
    if model not in PORTRAIT_MODELS:
        return "Pick one of the listed models."
    choices = {group: sent.get(group) for group in OPTIONS if sent.get(group)}
    for group, v in list(choices.items()):
        if group in MULTI and isinstance(v, list):
            v = choices[group] = list(dict.fromkeys(v))
            ok = (0 < len(v) <= MAX_MULTI and all(isinstance(x, str) and x in OPTIONS[group] for x in v)
                  and not (EXCLUSIVE in v and len(v) > 1))
        else:
            ok = isinstance(v, str) and v in OPTIONS[group]
        if not ok:
            return "Pick from the listed options."
    if conflict(choices):
        return conflict(choices)
    photo = sent.get("photo_url")
    if photo:
        if sent.get("consent") is not True:
            return "Tick the permission box first."
        if not link_ok(photo):
            return "Add the photo again."
    body = {"model": model, "prompt": build_prompt(choices, bool(photo)), "n": 1,
            "provider": {"allow_fallbacks": False}, "studio_tool": TOOLS["ai_influencer"], **sheet_shape(model)}
    if photo:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": photo}}]
    return body


def face_swap_request(sent: dict):
    """The image request for a photo Face Swap submission, or the message to refuse it with."""
    if sent.get("consent") is not True:
        return "Tick the permission box first."
    model = sent.get("model")
    if model not in PORTRAIT_MODELS:
        return "Pick one of the listed models."
    urls = [sent.get("target_url"), sent.get("face_url")]
    if not all(link_ok(u) for u in urls):
        return "Add both photos first."
    return {"model": model, "prompt": FACE_SWAP_PROMPT, "n": 1,
            "input_references": [{"type": "image_url", "image_url": {"url": u}} for u in urls],
            "provider": {"allow_fallbacks": False}, "studio_tool": TOOLS["face_swap_image"],
            **swap_shape(model, sent.get("width"), sent.get("height"))}
