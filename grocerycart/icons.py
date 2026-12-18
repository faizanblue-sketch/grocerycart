"""Emoji icon guessing for grocery items (used when an item has no uploaded picture)."""
import re

# (regex, emoji) - first match wins.
RULES = [
    (r"kolson", "🍝"),
    (r"cooking yeast|baking soda", "🧁"),
    (r"toilet|tissue|wipes", "🧻"),
    (r"veet", "🧴"),
    (r"knives|knife|fork|spoon|cutlery|ladle|tongs", "🍴"),
    (r"tea cup|saucer|mug|coffee", "☕"),
    (r"canned|\bcan\b", "🥫"),
    (r"\bjars?\b|container|dispenser", "🥡"),
    (r"masala|biryani|pullao|qorma|karahi|nihari|haleem|tikka|kabab|kabsa|chaat|spice mix|mix spices|fruit salad mix", "🍛"),
    (r"bitter gourd|bottle gourd|cucumber|okra", "🥒"),
    (r"bell pepper|capsicum", "🫑"),
    (r"chilli powder|kashmiri|green chill|red chilli|chilli", "🌶️"),
    (r"brinjal|eggplant", "🍆"),
    (r"lemon|lime", "🍋"),
    (r"potato", "🥔"),
    (r"carrot", "🥕"),
    (r"spinach|lettuce|salad leaves|mustard leaves|saag|coriander leaves|mint", "🥬"),
    (r"garlic", "🧄"),
    (r"ginger", "🫚"),
    (r"onion", "🧅"),
    (r"tomato", "🍅"),
    (r"banana", "🍌"),
    (r"apple", "🍎"),
    (r"orange|mandarin|tang ", "🍊"),
    (r"avocado", "🥑"),
    (r"pineapple", "🍍"),
    (r"papaya|peach|nectarine|apricot|plum|fig", "🍑"),
    (r"pear", "🍐"),
    (r"mango", "🥭"),
    (r"watermelon|sweet melon", "🍉"),
    (r"grape", "🍇"),
    (r"strawberr", "🍓"),
    (r"berr", "🫐"),
    (r"pomegranate", "🍎"),
    (r"kiwi", "🥝"),
    (r"coconut", "🥥"),
    (r"date", "🌴"),
    (r"chicken masala|butter chicken|chicken tikka", "🍛"),
    (r"chicken", "🍗"),
    (r"mince|qeema|kofta|beef|mutton|meat", "🥩"),
    (r"prawn", "🦐"),
    (r"pomfret|\bking\b|sea bass|sea bream|fish|tuna", "🐟"),
    (r"butter", "🧈"),
    (r"milk|yogurt", "🥛"),
    (r"cream", "🍦"),
    (r"cheese", "🧀"),
    (r"egg", "🥚"),
    (r"paratha|samosa|roll sheets", "🫓"),
    (r"sausage", "🌭"),
    (r"\bpeas\b", "🫛"),
    (r"rice|basmati", "🍚"),
    (r"flour|atta|semolina|suji|baisan", "🌾"),
    (r"sugar", "🍬"),
    (r"salt", "🧂"),
    (r"chickpea|channa|channay|channy|lentil|daal|\bdal\b|beans|rajma|lobia|gram", "🫘"),
    (r"yeast|baking soda", "🧁"),
    (r"\boil\b", "🫒"),
    (r"biryani|pullao|qorma|karahi|nihari|haleem|masala|tikka|kabab|kabsa|chaat|spice", "🍛"),
    (r"cumin|turmeric|pepper|cinnamon|coriander", "🌿"),
    (r"\btea\b", "🍵"),
    (r"rooh afza|syrup|drink", "🥤"),
    (r"bread|tortilla|khajla|rusk", "🍞"),
    (r"croissant", "🥐"),
    (r"muffin", "🧁"),
    (r"wafer|biscuit|oreo", "🍪"),
    (r"almond|pistachio|cashew|walnut|nuts|makhana", "🥜"),
    (r"seed", "🌻"),
    (r"chips|crisps|papad|poppadom", "🥔"),
    (r"chocolate|nutella|protein bar", "🍫"),
    (r"pasta|spaghetti", "🍝"),
    (r"canned|\bcan\b", "🥫"),
    (r"toothpaste|deodorant|balm|perfume|fragrance|shampoo|conditioner|body wash|sanitizer|veet|hand wash|soap", "🧴"),
    (r"sanitary", "🩹"),
    (r"detergent|laundry|fabric softener|cleaner", "🧼"),
    (r"sponge", "🧽"),
    (r"broom|wiper|cleaning cloth", "🧹"),
    (r"bin bag|cling film|storage bag|food storage", "🛍️"),
    (r"tissue|wipes|toilet", "🧻"),
    (r"disposable", "🥡"),
    (r"fork|spoon|knife|knives|cutlery|ladle|tongs", "🍴"),
    (r"mug|tea cup|coffee|saucer", "☕"),
    (r"glass|tumbler|juice|sippy|cup|jug|pitcher", "🥛"),
    (r"plate|platter|tray|bowl|casserole|dish", "🍽️"),
    (r"container|jar|dispenser|colander|strainer|measuring|organizer", "🥡"),
    (r"batter", "🔋"),
    (r"extension|cable|reel|usb|adapter|plug|socket", "🔌"),
    (r"bulb|\bled\b", "💡"),
]

SUB_RULES = [
    (r"vegetable", "🥦"), (r"fruit", "🍎"), (r"seafood", "🐟"), (r"meat", "🥩"),
    (r"dairy", "🥛"), (r"frozen", "🧊"), (r"spice", "🌶️"), (r"bakery", "🍞"),
    (r"personal|hygiene", "🧴"), (r"clean", "🧼"), (r"paper", "🧻"),
]

MAIN_DEFAULT = [
    ("vegetable", "🥦"), ("meat", "🥩"), ("dairy", "🥛"), ("pantry", "🌾"),
    ("spices", "🌶️"), ("bakery", "🍞"), ("pasta", "🍝"), ("personal", "🧴"),
    ("household", "🧼"), ("dinnerware", "🍽️"), ("cutlery", "🍴"),
    ("drinkware", "🥛"), ("kitchen", "🥡"), ("electronics", "🔌"),
]

# Soft pastel tile colours, picked per main category, shown behind the icon.
TILE_COLORS = ["#E8F5E9", "#FDECEA", "#E3F2FD", "#FFF8E1", "#FCE4EC", "#FFF3E0",
               "#EDE7F6", "#E0F7FA", "#F1F8E9", "#F3E5F5", "#E8EAF6", "#FBE9E7",
               "#E0F2F1", "#FFFDE7"]


def guess_icon(name: str, sub: str = "", main: str = "") -> str:
    n = (name or "").lower()
    for pat, emoji in RULES:
        if re.search(pat, n):
            return emoji
    s = (sub or "").lower()
    for pat, emoji in SUB_RULES:
        if re.search(pat, s):
            return emoji
    m = (main or "").lower()
    for key, emoji in MAIN_DEFAULT:
        if m.startswith(key):
            return emoji
    return "🛒"


def category_icon(main: str, sub: str = "") -> str:
    m = (main or "").lower()
    for key, emoji in MAIN_DEFAULT:
        if m.startswith(key):
            return emoji
    return guess_icon(sub or main)
