"""Chapter lists for the 2026-27 lesson plans (AP State Board, which follows the NCERT books for Classes 6-10).
Grade ids: 1 LKG, 2 UKG, 3-7 Classes 1-5, 8-12 Classes 6-10. Teachers can rename or reorder units in Lesson plans."""

MATHS = {
    8: ["Patterns in Mathematics", "Lines and Angles", "Number Play", "Data Handling and Presentation", "Prime Time",
        "Perimeter and Area", "Fractions", "Playing with Constructions", "Symmetry", "The Other Side of Zero"],
    9: ["Integers", "Fractions and Decimals", "Data Handling", "Simple Equations", "Lines and Angles",
        "The Triangle and its Properties", "Comparing Quantities", "Rational Numbers", "Perimeter and Area",
        "Algebraic Expressions", "Exponents and Powers", "Symmetry", "Visualising Solid Shapes"],
    10: ["Rational Numbers", "Linear Equations in One Variable", "Understanding Quadrilaterals", "Data Handling",
         "Squares and Square Roots", "Cubes and Cube Roots", "Comparing Quantities", "Algebraic Expressions and Identities",
         "Mensuration", "Exponents and Powers", "Direct and Inverse Proportions", "Factorisation", "Introduction to Graphs"],
    11: ["Number Systems", "Polynomials", "Coordinate Geometry", "Linear Equations in Two Variables",
         "Introduction to Euclid's Geometry", "Lines and Angles", "Triangles", "Quadrilaterals", "Circles",
         "Heron's Formula", "Surface Areas and Volumes", "Statistics"],
    12: ["Real Numbers", "Polynomials", "Pair of Linear Equations in Two Variables", "Quadratic Equations",
         "Arithmetic Progressions", "Triangles", "Coordinate Geometry", "Introduction to Trigonometry",
         "Some Applications of Trigonometry", "Circles", "Areas Related to Circles", "Surface Areas and Volumes",
         "Statistics", "Probability"],
    # primary
    3: ["Shapes and Space", "Numbers from 1 to 9", "Addition", "Subtraction", "Numbers from 10 to 20", "Time",
        "Measurement", "Numbers from 21 to 50", "Data Handling", "Patterns", "Numbers up to 100", "Money"],
    4: ["What is Long, What is Round?", "Counting in Groups", "How Much Can You Carry?", "Counting in Tens",
        "Patterns", "Footprints", "Jugs and Mugs", "Tens and Ones", "My Funday", "Add Our Points", "Lines and Lines",
        "Give and Take", "The Longest Step", "Birds Come, Birds Go", "How Many Ponytails?"],
    5: ["Where to Look From", "Fun with Numbers", "Give and Take", "Long and Short", "Shapes and Designs",
        "Fun with Give and Take", "Time Goes On", "Who is Heavier?", "How Many Times?", "Play with Patterns",
        "Jugs and Mugs", "Can We Share?", "Smart Charts", "Rupees and Paise"],
    6: ["Building with Bricks", "Long and Short", "A Trip to Bhopal", "Tick-Tick-Tick", "The Way the World Looks",
        "The Junk Seller", "Jugs and Mugs", "Carts and Wheels", "Halves and Quarters", "Play with Patterns",
        "Tables and Shares", "How Heavy? How Light?", "Fields and Fences", "Smart Charts"],
    7: ["The Fish Tale", "Shapes and Angles", "How Many Squares?", "Parts and Wholes", "Does it Look the Same?",
        "Be My Multiple, I'll be Your Factor", "Can You See the Pattern?", "Mapping Your Way", "Boxes and Sketches",
        "Tenths and Hundredths", "Area and its Boundary", "Smart Charts", "Ways to Multiply and Divide", "How Big? How Heavy?"],
    1: ["Big and Small", "Colours Around Us", "Shapes: Circle, Square, Triangle", "Numbers 1 to 10", "Counting Objects",
        "Before and After", "Numbers 11 to 20", "Patterns with Beads", "More and Less", "Numbers 21 to 30"],
    2: ["Numbers 1 to 50", "Shapes and Colours", "Counting in Tens", "Simple Addition", "Simple Subtraction",
        "Before, After, Between", "Numbers 51 to 100", "Money: Coins", "Time: Day and Night", "Patterns and Sorting"],
}

PHYS = {
    10: ["Force and Pressure", "Friction", "Sound", "Chemical Effects of Electric Current", "Some Natural Phenomena",
         "Light", "Coal and Petroleum", "Combustion and Flame", "Materials: Metals and Non-Metals", "Synthetic Fibres and Plastics"],
    11: ["Matter in Our Surroundings", "Is Matter Around Us Pure?", "Atoms and Molecules", "Structure of the Atom",
         "Motion", "Force and Laws of Motion", "Gravitation", "Work and Energy", "Sound"],
    12: ["Chemical Reactions and Equations", "Acids, Bases and Salts", "Metals and Non-metals", "Carbon and its Compounds",
         "Light: Reflection and Refraction", "The Human Eye and the Colourful World", "Electricity",
         "Magnetic Effects of Electric Current"],
}
BIO = {
    10: ["Crop Production and Management", "Microorganisms: Friend and Foe", "Conservation of Plants and Animals",
         "Cell: Structure and Functions", "Reproduction in Animals", "Reaching the Age of Adolescence",
         "Pollution of Air and Water"],
    11: ["The Fundamental Unit of Life", "Tissues", "Diversity in Living Organisms", "Why Do We Fall Ill?",
         "Natural Resources", "Improvement in Food Resources"],
    12: ["Life Processes", "Control and Coordination", "How do Organisms Reproduce?", "Heredity",
         "Our Environment", "Sustainable Management of Natural Resources"],
}
# Classes 4-7 (grades 6, 7 = Classes 4, 5 use EVS; grades 8, 9 = Classes 6, 7 use EVS as general science)
EVS = {
    1: ["My Body", "My Family", "My School", "Fruits and Vegetables", "Animals Around Us", "Good Habits",
        "Seasons and Weather", "Our Helpers", "Festivals We Celebrate", "Safety at Home and School"],
    2: ["Parts of the Body", "Food We Eat", "Our Home", "Plants Around Us", "Pet and Farm Animals", "Water",
        "Clothes We Wear", "Transport", "Our Village Bantumilli", "Keeping Clean"],
    3: ["Me and My Family", "Our Body", "Plants Around Us", "Animals Around Us", "Food", "Water",
        "Our Home", "Clothes", "Our Helpers", "Festivals", "Keeping Healthy", "Day and Night"],
    4: ["Our Family", "Plants and Leaves", "Water Everywhere", "Animal Homes", "The Food We Eat", "Houses of Many Kinds",
        "Our Friends the Animals", "Going Places", "Safety Rules", "Our Neighbourhood", "Weather and Seasons", "Clean Surroundings"],
    5: ["Poonam's Day Out", "The Plant Fairy", "Water O' Water!", "Our First School", "Chhotu's House", "Foods We Eat",
        "Saying Without Speaking", "Flying High", "It's Raining", "What is Cooking", "From Here to There", "Work We Do"],
    6: ["Going to School", "Ear to Ear", "A Day with Nandu", "The Story of Amrita", "Anita and the Honeybees",
        "Omana's Journey", "From the Window", "Reaching Grandmother's House", "Changing Families", "Hu Tu Tu, Hu Tu Tu",
        "The Valley of Flowers", "Changing Times", "A River's Tale", "Basva's Farm"],
    7: ["Super Senses", "A Snake Charmer's Story", "From Tasting to Digesting", "Mangoes Round the Year",
        "Seeds and Seeds", "Every Drop Counts", "Experiments with Water", "A Treat for Mosquitoes",
        "Up You Go!", "Walls Tell Stories", "Sunita in Space", "What if it Finishes...?", "A Shelter so High!", "When the Earth Shook!"],
    8: ["The Wonderful World of Science", "Diversity in the Living World", "Mindful Eating: A Path to a Healthy Body",
        "Exploring Magnets", "Measurement of Length and Motion", "Materials Around Us", "Temperature and its Measurement",
        "A Journey through States of Water", "Methods of Separation in Everyday Life",
        "Living Creatures: Exploring their Characteristics", "Nature's Treasures", "Beyond Earth"],
    9: ["Nutrition in Plants", "Nutrition in Animals", "Heat", "Acids, Bases and Salts", "Physical and Chemical Changes",
        "Respiration in Organisms", "Transportation in Animals and Plants", "Reproduction in Plants", "Motion and Time",
        "Electric Current and its Effects", "Light", "Forests: Our Lifeline", "Wastewater Story"],
}
SOCIAL = {
    10: ["How, When and Where", "From Trade to Territory", "Ruling the Countryside", "When People Rebel: 1857 and After",
         "Resources", "Land, Soil, Water, Natural Vegetation and Wildlife Resources", "Agriculture", "Industries",
         "The Indian Constitution", "Understanding Secularism", "Parliament and the Making of Laws", "Judiciary"],
    11: ["The French Revolution", "Socialism in Europe and the Russian Revolution", "Nazism and the Rise of Hitler",
         "India: Size and Location", "Physical Features of India", "Drainage", "Climate", "Natural Vegetation and Wildlife",
         "Population", "What is Democracy? Why Democracy?", "Constitutional Design", "Electoral Politics",
         "Working of Institutions", "The Story of Village Palampur", "People as Resource", "Poverty as a Challenge",
         "Food Security in India"],
    12: ["The Rise of Nationalism in Europe", "Nationalism in India", "The Making of a Global World",
         "Print Culture and the Modern World", "Resources and Development", "Water Resources", "Agriculture",
         "Minerals and Energy Resources", "Manufacturing Industries", "Power Sharing", "Federalism", "Political Parties",
         "Outcomes of Democracy", "Development", "Sectors of the Indian Economy", "Money and Credit",
         "Globalisation and the Indian Economy"],
}
ENGLISH = {
    1: ["Letters A to M", "Letters N to Z", "Phonics: Short Vowel Sounds", "My First Words", "Rhyme: Twinkle Twinkle",
        "Colours and Shapes Words", "Small and Capital Letters", "Picture Talk", "Three-Letter Words", "Rhyme: Rain Rain Go Away"],
    2: ["Revision of A to Z", "Phonics: Blends", "Naming Words", "Rhyme: Humpty Dumpty", "Story: The Thirsty Crow",
        "Action Words", "Opposites", "Picture Composition", "Simple Sentences", "Story: The Lion and the Mouse"],
    3: ["A Happy Child", "Three Little Pigs", "After a Bath", "The Bubble, the Straw and the Shoe", "One Little Kitten",
        "Lalu and Peelu", "Once I Saw a Little Bird", "Mittu and the Yellow Mango", "Merry-Go-Round", "Circle",
        "Mary Had a Little Lamb", "A Kite", "Sundari", "The Tiger and the Mosquito"],
    4: ["First Day at School", "Haldi's Adventure", "I am Lucky!", "I Want", "A Smile", "The Wind and the Sun",
        "Rain", "Storm in the Garden", "Zoo Manners", "Funny Bunny", "Mr. Nobody", "Curlylocks and the Three Bears"],
    5: ["Good Morning", "The Magic Garden", "Bird Talk", "Nina and the Baby Sparrows", "Little by Little",
        "The Enormous Turnip", "Sea Song", "A Little Fish Story", "The Balloon Man", "The Yellow Butterfly",
        "Trains", "The Story of the Road"],
    6: ["Wake Up!", "Neha's Alarm Clock", "Noses", "The Little Fir Tree", "Run!", "Nasruddin's Aim", "Why?",
        "Alice in Wonderland", "Don't be Afraid of the Dark", "Helen Keller", "The Donkey", "The Milkman's Cow"],
    7: ["Ice-cream Man", "Wonderful Waste!", "Teamwork", "Flying Together", "My Shadow", "Robinson Crusoe Discovers a Footprint",
        "Crying", "My Elder Brother", "The Lazy Frog", "Rip Van Winkle", "Class Discussion", "The Talkative Barber"],
    8: ["Unit 1: Fables and Folk Tales", "Unit 2: Friendship", "Unit 3: Nurturing Nature", "Unit 4: Sports and Wellness",
        "Unit 5: Culture and Tradition", "Grammar: Nouns and Pronouns", "Grammar: Tenses", "Writing: Letters and Notices"],
    9: ["Three Questions", "A Gift of Chappals", "Gopal and the Hilsa Fish", "The Ashes That Made Trees Bloom", "Quality",
        "Expert Detectives", "The Invention of Vita-Wonk", "Fire: Friend and Foe", "A Bicycle in Good Repair", "The Story of Cricket"],
    10: ["The Best Christmas Present in the World", "The Tsunami", "Glimpses of the Past", "Bepin Choudhury's Lapse of Memory",
         "The Summit Within", "This is Jody's Fawn", "A Visit to Cambridge", "A Short Monsoon Diary"],
    11: ["The Fun They Had", "The Sound of Music", "The Little Girl", "A Truly Beautiful Mind", "The Snake and the Mirror",
         "My Childhood", "Reach for the Top", "Kathmandu", "If I Were You"],
    12: ["A Letter to God", "Nelson Mandela: Long Walk to Freedom", "Two Stories about Flying", "From the Diary of Anne Frank",
         "Glimpses of India", "Mijbil the Otter", "Madam Rides the Bus", "The Sermon at Benares", "The Proposal"],
}
TELUGU_PRIMARY = ["Aksharalu: Achchulu (vowels)", "Aksharalu: Hallulu (consonants)", "Gunintalu", "Ottulu",
                  "Chinna padalu (simple words)", "Geyalu (rhymes)", "Chinna kathalu (short stories)", "Vakyalu (sentences)",
                  "Neeti padyalu", "Chadavadam, rayadam (reading and writing practice)"]
TELUGU_HIGH = ["Padyalu: Neeti padyalu", "Gadyam: Katha", "Lekha rachana (letter writing)", "Vyakaranam: Sandhulu",
               "Vyakaranam: Samasalu", "Upavachakam (supplementary reader)", "Vyasa rachana (essay writing)",
               "Samethalu and podupu kathalu", "Avagahana (comprehension)", "Vyakaranam: Alankaramulu",
               "Padyalu: Satakam padyalu", "Gadyam: Jeevita charitra (biography)"]
HINDI = ["Varnamala aur matrayen", "Kahani (story)", "Kavita (poem)", "Patra lekhan (letter writing)",
         "Vyakaran: Sangya aur Sarvanam", "Vyakaran: Kriya aur Visheshan", "Nibandh (essay)", "Anuchhed lekhan",
         "Apathit gadyansh (unseen passage)", "Muhavare aur lokoktiyan", "Samvad lekhan (dialogue)"]
PRE_PRIMARY = {  # LKG and UKG
    "Telugu": ["Achchulu: a to ah", "Hallulu: ka to gna", "Hallulu: cha to na", "Akshara geyalu", "Chinna padalu",
               "Bommala tho aksharalu", "Rayadam practice", "Revision"],
    "English": ["Letters A to E", "Letters F to J", "Letters K to O", "Letters P to T", "Letters U to Z",
                "Phonics sounds", "Small letters", "Two- and three-letter words"],
    "Mathematics": ["Numbers 1 to 10", "Shapes: circle, square, triangle", "Colours", "Big and small", "Numbers 11 to 20",
                    "Counting objects", "Before and after", "Numbers 21 to 50"],
    "Environmental Studies (EVS)": ["My body", "My family", "My school", "Fruits", "Vegetables", "Animals", "Birds",
                                    "Our helpers"],
    "Rhymes & Stories": ["Rhyme: Twinkle Twinkle Little Star", "Rhyme: Johny Johny Yes Papa", "Story: The Thirsty Crow",
                         "Telugu geyam: Chandamama raave", "Rhyme: Baa Baa Black Sheep", "Story: The Hare and the Tortoise",
                         "Action songs", "Story: The Greedy Dog"],
}
COMPUTER = {
    "low": ["Parts of a Computer", "Uses of a Computer", "Mouse and Keyboard", "Paint: Drawing Shapes",
            "Typing Practice", "Taking Care of a Computer", "Paint: Colours and Tools", "Fun with Typing Games"],
    "mid": ["Computer Hardware and Software", "Windows Basics", "Files and Folders", "MS Word: Typing and Formatting",
            "MS Word: Tables and Pictures", "The Internet and Safe Browsing", "Email Basics", "MS PowerPoint: First Slides"],
    "high": ["Number Systems in Computers", "MS Excel: Data and Formulas", "MS Excel: Charts", "MS PowerPoint: Presentations",
             "Internet Safety and Cyber Ethics", "HTML: First Web Page", "HTML: Lists, Links and Images", "Database Basics"],
}
CODING = {
    "mid": ["What is Coding?", "Algorithms in Daily Life", "Scratch: Sprites and Motion", "Scratch: Loops",
            "Scratch: Events and Messages", "Scratch: Making a Game", "Flowcharts", "Mini Project"],
    "high": ["Algorithms and Flowcharts", "Python: Getting Started", "Python: Variables and Input", "Python: If and Else",
             "Python: Loops", "Python: Lists", "Python: Functions", "Mini Project: Quiz Game"],
}
PE = ["Warm-up and Stretching", "Running and Relays", "Kho-Kho", "Kabaddi", "Yoga Asanas", "Ball Games",
      "Athletics: Long Jump", "Throwball and Volleyball", "Team Games and Fair Play", "Sports Day Practice"]
ART = ["Lines and Shapes", "Colouring with Crayons", "Paper Folding", "Clay Modelling", "Rangoli Designs",
       "Greeting Card Making", "Leaf and Vegetable Printing", "Festival Decorations", "Collage Work", "Free Drawing"]

SUBJECT_IDS = {1: "Telugu", 2: "English", 3: "Hindi", 4: "Mathematics", 5: "Environmental Studies (EVS)",
               6: "Physical Science", 7: "Biological Science", 8: "Social Studies", 9: "Computer Science",
               10: "Physical Education", 11: "Art & Craft", 12: "Rhymes & Stories", 13: "Coding Basics"}


def chapters(grade_id: int, subject_name: str) -> list[str]:
    n = subject_name
    if grade_id in (1, 2) and n in PRE_PRIMARY:
        return PRE_PRIMARY[n]
    if n == "Mathematics":
        return MATHS[grade_id]
    if n == "Physical Science":
        return PHYS.get(grade_id, [])
    if n == "Biological Science":
        return BIO.get(grade_id, [])
    if n == "Environmental Studies (EVS)":
        return EVS.get(grade_id, [])
    if n == "Social Studies":
        return SOCIAL.get(grade_id, [])
    if n == "English":
        return ENGLISH[grade_id]
    if n == "Telugu":
        return TELUGU_PRIMARY if grade_id <= 5 else TELUGU_HIGH
    if n == "Hindi":
        return HINDI
    if n == "Computer Science":
        return COMPUTER["low" if grade_id <= 7 else "mid" if grade_id <= 9 else "high"]
    if n == "Coding Basics":
        return CODING["mid" if grade_id <= 9 else "high"]
    if n == "Physical Education":
        return PE
    if n == "Art & Craft":
        return ART
    if n == "Rhymes & Stories":
        return PRE_PRIMARY["Rhymes & Stories"]
    return []
