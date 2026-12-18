"""Question bank for the 2026-27 practice tests. Maths questions are worked out from numbers, so every answer is right;
the others are standard textbook facts. Each item: (question, [options], index of the right option)."""
import random

SCIENCE_MIDDLE = [
    ("Which part of the plant makes food?", ["Root", "Leaf", "Stem", "Flower"], 1),
    ("Water boils at what temperature at sea level?", ["50 °C", "80 °C", "100 °C", "120 °C"], 2),
    ("Which gas do plants take in for photosynthesis?", ["Oxygen", "Nitrogen", "Carbon dioxide", "Hydrogen"], 2),
    ("A magnet attracts which of these?", ["Wood", "Iron nail", "Plastic", "Paper"], 1),
    ("Which of these is a source of protein?", ["Rice", "Dal", "Sugar", "Oil"], 1),
    ("The SI unit of length is", ["Metre", "Kilogram", "Second", "Litre"], 0),
    ("Which of these is a good conductor of heat?", ["Wood", "Plastic", "Copper", "Cloth"], 2),
    ("Turmeric turns red in", ["Acid", "Soap solution", "Water", "Salt solution"], 1),
    ("Which organ pumps blood in our body?", ["Lungs", "Kidney", "Heart", "Liver"], 2),
    ("Separating husk from grain by wind is called", ["Winnowing", "Sieving", "Filtration", "Churning"], 0),
    ("Light travels in a", ["Curved line", "Straight line", "Circle", "Zig-zag"], 1),
    ("Rusting of iron is a", ["Physical change", "Chemical change", "Reversible change", "No change"], 1),
]
PHYSICS_HIGH = [
    ("The SI unit of force is", ["Joule", "Newton", "Watt", "Pascal"], 1),
    ("Speed of light in vacuum is about", ["3 × 10⁸ m/s", "3 × 10⁵ m/s", "340 m/s", "1500 m/s"], 0),
    ("Ohm's law relates", ["V, I and R", "F, m and a", "P, V and T", "m, v and E"], 0),
    ("A concave mirror is used in", ["Rear-view mirror", "Torch reflector", "Window glass", "Periscope only"], 1),
    ("The pH of pure water is", ["0", "5", "7", "14"], 2),
    ("Which is a noble gas?", ["Neon", "Oxygen", "Chlorine", "Sodium"], 0),
    ("Sound cannot travel through", ["Water", "Air", "Steel", "Vacuum"], 3),
    ("1 kWh is equal to", ["3.6 × 10⁶ J", "1000 J", "3600 J", "36 J"], 0),
    ("The chemical formula of common salt is", ["KCl", "NaCl", "CaCO₃", "NaOH"], 1),
    ("Work done is zero when force and displacement are", ["Parallel", "Opposite", "Perpendicular", "Equal"], 2),
    ("An atom's nucleus contains", ["Electrons only", "Protons and neutrons", "Neutrons and electrons", "Only protons"], 1),
    ("Acids turn blue litmus", ["Red", "Green", "Yellow", "No change"], 0),
]
BIOLOGY_HIGH = [
    ("The powerhouse of the cell is", ["Nucleus", "Mitochondria", "Ribosome", "Golgi body"], 1),
    ("Which blood cells fight infection?", ["Red blood cells", "White blood cells", "Platelets", "Plasma"], 1),
    ("Photosynthesis takes place in", ["Mitochondria", "Chloroplast", "Nucleus", "Vacuole"], 1),
    ("The basic unit of heredity is the", ["Cell", "Gene", "Tissue", "Organ"], 1),
    ("Insulin is made by the", ["Liver", "Pancreas", "Thyroid", "Kidney"], 1),
    ("Which is a vector of malaria?", ["Housefly", "Female Anopheles mosquito", "Cockroach", "Rat"], 1),
    ("The functional unit of the kidney is the", ["Neuron", "Nephron", "Alveolus", "Villus"], 1),
    ("Plant cells differ from animal cells by having a", ["Cell membrane", "Cell wall", "Nucleus", "Cytoplasm"], 1),
    ("Which vitamin do we get from sunlight?", ["Vitamin A", "Vitamin C", "Vitamin D", "Vitamin K"], 2),
    ("Xylem carries", ["Food", "Water and minerals", "Hormones", "Oxygen"], 1),
    ("The part of the brain that keeps balance is the", ["Cerebrum", "Cerebellum", "Medulla", "Pons"], 1),
    ("Ozone layer protects us from", ["Infrared rays", "Ultraviolet rays", "Radio waves", "Sound"], 1),
]
EVS = [
    ("How many legs does an insect have?", ["4", "6", "8", "10"], 1),
    ("Which animal gives us milk?", ["Hen", "Cow", "Dog", "Parrot"], 1),
    ("We should drink water that is", ["Muddy", "Clean and boiled", "From a pond", "Salty"], 1),
    ("Which is a festival of harvest in Andhra Pradesh?", ["Sankranti", "Holi", "Onam", "Baisakhi"], 0),
    ("The sun rises in the", ["West", "North", "East", "South"], 2),
    ("Which of these lives in water?", ["Fish", "Cat", "Goat", "Cow"], 0),
    ("We breathe in", ["Carbon dioxide", "Oxygen", "Smoke", "Steam"], 1),
    ("Which season comes after summer?", ["Winter", "Rainy", "Spring", "Autumn"], 1),
    ("Who helps us when we are sick?", ["Doctor", "Driver", "Tailor", "Farmer"], 0),
    ("Which part of the body helps us see?", ["Ears", "Nose", "Eyes", "Tongue"], 2),
    ("A bird's home is called a", ["Den", "Nest", "Hive", "Burrow"], 1),
    ("Which of these is a fruit?", ["Carrot", "Mango", "Potato", "Onion"], 1),
]
SOCIAL = [
    ("The capital of Andhra Pradesh is", ["Hyderabad", "Amaravati", "Chennai", "Bengaluru"], 1),
    ("The Indian Constitution came into force on", ["15 August 1947", "26 January 1950", "2 October 1948", "26 November 1949"], 1),
    ("The longest river in India is the", ["Krishna", "Godavari", "Ganga", "Narmada"], 2),
    ("Bantumilli is in which district?", ["Krishna", "Guntur", "Kurnool", "Nellore"], 0),
    ("Who is called the Father of the Indian Constitution?", ["Mahatma Gandhi", "B. R. Ambedkar", "Jawaharlal Nehru", "Sardar Patel"], 1),
    ("The French Revolution began in", ["1689", "1789", "1857", "1917"], 1),
    ("The Tropic of Cancer passes through India.", ["True", "False", "Only in the south", "Only in islands"], 0),
    ("Lok Sabha members are elected for", ["2 years", "4 years", "5 years", "6 years"], 2),
    ("The Revolt of 1857 started at", ["Meerut", "Delhi", "Kolkata", "Mumbai"], 0),
    ("Black soil is best suited for growing", ["Rice", "Cotton", "Tea", "Coffee"], 1),
    ("The Reserve Bank of India issues", ["Coins only", "Currency notes", "Stamps", "Cheques"], 1),
    ("Which line separates India and Pakistan?", ["McMahon Line", "Radcliffe Line", "Durand Line", "LoC only"], 1),
]
ENGLISH = [
    ("Choose the noun: 'The girl sang sweetly.'", ["sang", "girl", "sweetly", "the"], 1),
    ("The plural of 'child' is", ["childs", "childes", "children", "childrens"], 2),
    ("Pick the correct sentence.", ["She go to school.", "She goes to school.", "She going to school.", "She gone to school."], 1),
    ("The opposite of 'brave' is", ["bold", "coward", "strong", "kind"], 1),
    ("Fill in: 'I have been waiting ___ two hours.'", ["since", "for", "from", "by"], 1),
    ("Which word is an adjective?", ["quickly", "happy", "run", "and"], 1),
    ("The past tense of 'write' is", ["writed", "wrote", "written", "writes"], 1),
    ("Choose the article: '___ apple a day keeps the doctor away.'", ["A", "An", "The", "No article"], 1),
    ("A synonym of 'big' is", ["tiny", "large", "thin", "short"], 1),
    ("Which is a conjunction?", ["but", "under", "blue", "slowly"], 0),
    ("'He said, \"I am tired.\"' In indirect speech:", ["He said that he was tired.", "He said that I am tired.", "He says he tired.", "He told I was tired."], 0),
    ("Choose the correct spelling.", ["Recieve", "Receive", "Receeve", "Riceive"], 1),
]
TELUGU = [
    ("తెలుగు అచ్చులు ఎన్ని?", ["10", "16", "36", "56"], 1),
    ("'అమ్మ' అనే పదంలో ఎన్ని అక్షరాలు ఉన్నాయి?", ["1", "2", "3", "4"], 1),
    ("'పుస్తకం' బహువచనం", ["పుస్తకాలు", "పుస్తకము", "పుస్తకి", "పుస్తకం"], 0),
    ("'వేమన' ఏ రకమైన పద్యాలు రాశారు?", ["శతక పద్యాలు", "నవలలు", "నాటకాలు", "కథలు"], 0),
    ("'సూర్యుడు' కు పర్యాయపదం", ["చంద్రుడు", "భానుడు", "సముద్రం", "ఆకాశం"], 1),
    ("'పెద్ద' కు వ్యతిరేక పదం", ["చిన్న", "పొడవు", "ఎత్తు", "మంచి"], 0),
    ("'విద్యాలయం' సంధి విడదీయగా", ["విద్య + ఆలయం", "విద్యా + లయం", "వి + ద్యాలయం", "విద్ + యాలయం"], 0),
    ("తెలుగు భాషా దినోత్సవం ఎప్పుడు?", ["ఆగస్టు 29", "జనవరి 26", "నవంబర్ 1", "సెప్టెంబర్ 5"], 0),
]
HINDI = [
    ("'कमल' किस प्रकार की संज्ञा है?", ["जातिवाचक", "व्यक्तिवाचक", "भाववाचक", "समूहवाचक"], 0),
    ("'लड़का' का बहुवचन", ["लड़के", "लड़कों", "लड़कियाँ", "लड़का"], 0),
    ("'दिन' का विलोम", ["रात", "सुबह", "शाम", "दोपहर"], 0),
    ("'पानी' का पर्यायवाची", ["जल", "आग", "हवा", "धरती"], 0),
    ("हिंदी दिवस कब मनाया जाता है?", ["14 सितंबर", "15 अगस्त", "2 अक्टूबर", "26 जनवरी"], 0),
    ("'मैं स्कूल ___ हूँ।'", ["जाता", "जाती", "जाते", "दोनों पहले"], 3),
    ("'सुंदर' कौन-सा शब्द है?", ["विशेषण", "क्रिया", "संज्ञा", "सर्वनाम"], 0),
    ("'प्रेमचंद' क्या थे?", ["कथाकार", "गायक", "खिलाड़ी", "चित्रकार"], 0),
]
COMPUTER = [
    ("The brain of the computer is the", ["Monitor", "CPU", "Keyboard", "Mouse"], 1),
    ("Which is an input device?", ["Printer", "Monitor", "Keyboard", "Speaker"], 2),
    ("1 byte is equal to", ["4 bits", "8 bits", "16 bits", "1024 bits"], 1),
    ("HTML is used to make", ["Web pages", "Photos", "Songs", "Spreadsheets only"], 0),
    ("Which key deletes the letter to the left of the cursor?", ["Delete", "Backspace", "Enter", "Shift"], 1),
    ("A strong password should have", ["Only your name", "Letters, numbers and symbols", "1234", "Your birthday"], 1),
    ("In Excel, a formula starts with", ["=", "#", "@", "&"], 0),
    ("Which is a web browser?", ["Chrome", "Word", "Paint", "Excel"], 0),
]


def maths(grade_id: int, rng: random.Random):
    """A worked arithmetic question for the class level; returns (text, options, answer index)."""
    lvl = grade_id - 2  # class number
    if lvl <= 1:
        a, b = rng.randint(1, 9), rng.randint(1, 9)
        q, ans = f"{a} + {b} = ?", a + b
    elif lvl <= 3:
        a, b = rng.randint(10, 99), rng.randint(10, 99)
        if rng.random() < .5:
            q, ans = f"{a} + {b} = ?", a + b
        else:
            a, b = max(a, b), min(a, b)
            q, ans = f"{a} − {b} = ?", a - b
    elif lvl <= 5:
        a, b = rng.randint(12, 99), rng.randint(3, 9)
        q, ans = f"{a} × {b} = ?", a * b
    elif lvl <= 7:
        k = rng.choice(["pct", "lcm", "frac"])
        if k == "pct":
            p, n = rng.choice([10, 20, 25, 50]), rng.choice([40, 80, 120, 200, 360])
            q, ans = f"What is {p}% of {n}?", p * n // 100
        elif k == "lcm":
            a, b = rng.choice([(4, 6), (6, 8), (3, 5), (9, 12), (8, 12), (10, 15)])
            from math import lcm
            q, ans = f"The LCM of {a} and {b} is", lcm(a, b)
        else:
            a = rng.randint(2, 9)
            q, ans = f"Solve: x + {a} = {a + 7}. x = ?", 7
    else:
        k = rng.choice(["eq", "sq", "area", "ap"])
        if k == "eq":
            x, a, b = rng.randint(2, 12), rng.randint(2, 6), rng.randint(1, 20)
            q, ans = f"Solve: {a}x + {b} = {a * x + b}. x = ?", x
        elif k == "sq":
            n = rng.randint(11, 25)
            q, ans = f"√{n * n} = ?", n
        elif k == "area":
            l, w = rng.randint(5, 20), rng.randint(3, 15)
            q, ans = f"Area of a rectangle {l} cm by {w} cm (in cm²) is", l * w
        else:
            a, d = rng.randint(1, 9), rng.randint(2, 6)
            q, ans = f"In the AP {a}, {a + d}, {a + 2 * d}, …, the 10th term is", a + 9 * d
    opts = {ans}
    while len(opts) < 4:
        opts.add(ans + rng.choice([-3, -2, -1, 1, 2, 3, 5, 10]))
    opts = sorted(opts)
    return q, [str(o) for o in opts], opts.index(ans)


def bank(subject: str, grade_id: int):
    if subject == "Physical Science":
        return PHYSICS_HIGH if grade_id >= 11 else SCIENCE_MIDDLE
    if subject == "Biological Science":
        return BIOLOGY_HIGH if grade_id >= 11 else SCIENCE_MIDDLE
    return {"Environmental Studies (EVS)": EVS if grade_id <= 7 else SCIENCE_MIDDLE, "Social Studies": SOCIAL,
            "English": ENGLISH, "Telugu": TELUGU, "Hindi": HINDI, "Computer Science": COMPUTER}.get(subject)
