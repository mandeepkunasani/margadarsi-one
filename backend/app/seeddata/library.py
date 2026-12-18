"""Starter catalogue for the school library: about 2,000 titles across every kind of book, two copies of each,
each copy with its own accession number. Runs once; a system setting records that it ran. The admin can edit or
remove any title afterwards."""
from sqlalchemy import func, select

from ..models.core import SystemSetting
from ..models.operations import Book, BookCopy

FLAG = "starter_library_2026"
COPIES = 2

# Well-known titles: (title, author, publisher, language)
REAL: dict[str, list[tuple[str, str, str, str]]] = {
    "IIT / JEE Foundation": [
        ("Concepts of Physics, Part 1", "H. C. Verma", "Bharati Bhawan", "English"),
        ("Concepts of Physics, Part 2", "H. C. Verma", "Bharati Bhawan", "English"),
        ("Problems in General Physics", "I. E. Irodov", "Arihant", "English"),
        ("Fundamentals of Physics", "Halliday, Resnick and Walker", "Wiley", "English"),
        ("Physics for Joint Entrance Examination", "D. C. Pandey", "Arihant", "English"),
        ("Objective Mathematics", "R. D. Sharma", "Dhanpat Rai", "English"),
        ("Problems Plus in IIT Mathematics", "A. Das Gupta", "Bharati Bhawan", "English"),
        ("Higher Algebra", "Hall and Knight", "Arihant", "English"),
        ("Plane Trigonometry", "S. L. Loney", "Arihant", "English"),
        ("The Elements of Coordinate Geometry", "S. L. Loney", "Arihant", "English"),
        ("Differential Calculus", "Amit M. Agarwal", "Arihant", "English"),
        ("Integral Calculus", "Amit M. Agarwal", "Arihant", "English"),
        ("Physical Chemistry", "O. P. Tandon", "G. R. Bathla", "English"),
        ("Organic Chemistry", "Morrison and Boyd", "Pearson", "English"),
        ("Concise Inorganic Chemistry", "J. D. Lee", "Wiley", "English"),
        ("Numerical Chemistry", "P. Bahadur", "G. R. Bathla", "English"),
        ("Challenge and Thrill of Pre-College Mathematics", "Krishnamurthy and others", "New Age", "English"),
        ("Mathematical Circles", "Fomin, Genkin and Itenberg", "Universities Press", "English"),
        ("An Excursion in Mathematics", "Modak and others", "Bhaskaracharya Pratishthana", "English"),
        ("Problem-Solving Strategies", "Arthur Engel", "Springer", "English"),
        ("Pathfinder for Olympiad Mathematics", "Vikash Tiwari and V. Seshan", "Pearson", "English"),
        ("Olympiad Champs Science, Class 6", "Disha Experts", "Disha", "English"),
        ("Olympiad Champs Science, Class 7", "Disha Experts", "Disha", "English"),
        ("Olympiad Champs Science, Class 8", "Disha Experts", "Disha", "English"),
        ("Olympiad Champs Mathematics, Class 6", "Disha Experts", "Disha", "English"),
        ("Olympiad Champs Mathematics, Class 7", "Disha Experts", "Disha", "English"),
        ("Olympiad Champs Mathematics, Class 8", "Disha Experts", "Disha", "English"),
        ("NTSE Stage 1 Guide", "Arihant Experts", "Arihant", "English"),
        ("KVPY Practice Papers", "Arihant Experts", "Arihant", "English"),
        ("Objective NCERT at your Fingertips: Physics", "MTG Editorial Board", "MTG", "English"),
        ("Objective NCERT at your Fingertips: Chemistry", "MTG Editorial Board", "MTG", "English"),
        ("Objective NCERT at your Fingertips: Biology", "MTG Editorial Board", "MTG", "English"),
    ],
    "Stories and Fiction": [
        ("The Adventures of Tom Sawyer", "Mark Twain", "Penguin", "English"),
        ("Adventures of Huckleberry Finn", "Mark Twain", "Penguin", "English"),
        ("Treasure Island", "Robert Louis Stevenson", "Penguin", "English"),
        ("Kidnapped", "Robert Louis Stevenson", "Penguin", "English"),
        ("Alice's Adventures in Wonderland", "Lewis Carroll", "Penguin", "English"),
        ("Through the Looking-Glass", "Lewis Carroll", "Penguin", "English"),
        ("The Jungle Book", "Rudyard Kipling", "Penguin", "English"),
        ("Just So Stories", "Rudyard Kipling", "Penguin", "English"),
        ("Kim", "Rudyard Kipling", "Penguin", "English"),
        ("Black Beauty", "Anna Sewell", "Penguin", "English"),
        ("Little Women", "Louisa May Alcott", "Penguin", "English"),
        ("Heidi", "Johanna Spyri", "Penguin", "English"),
        ("The Secret Garden", "Frances Hodgson Burnett", "Penguin", "English"),
        ("A Little Princess", "Frances Hodgson Burnett", "Penguin", "English"),
        ("Peter Pan", "J. M. Barrie", "Penguin", "English"),
        ("The Wind in the Willows", "Kenneth Grahame", "Penguin", "English"),
        ("Pinocchio", "Carlo Collodi", "Penguin", "English"),
        ("Gulliver's Travels", "Jonathan Swift", "Penguin", "English"),
        ("Robinson Crusoe", "Daniel Defoe", "Penguin", "English"),
        ("Around the World in Eighty Days", "Jules Verne", "Penguin", "English"),
        ("Twenty Thousand Leagues Under the Sea", "Jules Verne", "Penguin", "English"),
        ("Journey to the Centre of the Earth", "Jules Verne", "Penguin", "English"),
        ("The Call of the Wild", "Jack London", "Penguin", "English"),
        ("White Fang", "Jack London", "Penguin", "English"),
        ("Oliver Twist", "Charles Dickens", "Penguin", "English"),
        ("A Christmas Carol", "Charles Dickens", "Penguin", "English"),
        ("David Copperfield", "Charles Dickens", "Penguin", "English"),
        ("Great Expectations", "Charles Dickens", "Penguin", "English"),
        ("The Prince and the Pauper", "Mark Twain", "Penguin", "English"),
        ("The Hound of the Baskervilles", "Arthur Conan Doyle", "Penguin", "English"),
        ("The Adventures of Sherlock Holmes", "Arthur Conan Doyle", "Penguin", "English"),
        ("The Lost World", "Arthur Conan Doyle", "Penguin", "English"),
        ("The Time Machine", "H. G. Wells", "Penguin", "English"),
        ("The Invisible Man", "H. G. Wells", "Penguin", "English"),
        ("The War of the Worlds", "H. G. Wells", "Penguin", "English"),
        ("Anne of Green Gables", "L. M. Montgomery", "Penguin", "English"),
        ("The Swiss Family Robinson", "Johann David Wyss", "Penguin", "English"),
        ("Aesop's Fables", "Aesop", "Penguin", "English"),
        ("Grimms' Fairy Tales", "Brothers Grimm", "Penguin", "English"),
        ("Hans Christian Andersen's Fairy Tales", "Hans Christian Andersen", "Penguin", "English"),
        ("The Arabian Nights", "Traditional", "Penguin", "English"),
        ("Pride and Prejudice", "Jane Austen", "Penguin", "English"),
        ("Jane Eyre", "Charlotte Bronte", "Penguin", "English"),
        ("Animal Farm", "George Orwell", "Penguin", "English"),
        ("The Old Man and the Sea", "Ernest Hemingway", "Scribner", "English"),
        ("To Kill a Mockingbird", "Harper Lee", "HarperCollins", "English"),
        ("Charlotte's Web", "E. B. White", "HarperCollins", "English"),
        ("Stuart Little", "E. B. White", "HarperCollins", "English"),
        ("Matilda", "Roald Dahl", "Puffin", "English"),
        ("Charlie and the Chocolate Factory", "Roald Dahl", "Puffin", "English"),
        ("The BFG", "Roald Dahl", "Puffin", "English"),
        ("Fantastic Mr Fox", "Roald Dahl", "Puffin", "English"),
        ("James and the Giant Peach", "Roald Dahl", "Puffin", "English"),
        ("Danny, the Champion of the World", "Roald Dahl", "Puffin", "English"),
        ("The Witches", "Roald Dahl", "Puffin", "English"),
        ("The Lion, the Witch and the Wardrobe", "C. S. Lewis", "HarperCollins", "English"),
        ("The Hobbit", "J. R. R. Tolkien", "HarperCollins", "English"),
        ("The Little Prince", "Antoine de Saint-Exupery", "Penguin", "English"),
        ("Wonder", "R. J. Palacio", "Penguin", "English"),
        ("Holes", "Louis Sachar", "Bloomsbury", "English"),
        ("Hatchet", "Gary Paulsen", "Simon and Schuster", "English"),
        ("Bridge to Terabithia", "Katherine Paterson", "HarperCollins", "English"),
        ("The Famous Five: Five on a Treasure Island", "Enid Blyton", "Hachette", "English"),
        ("The Famous Five: Five Go Adventuring Again", "Enid Blyton", "Hachette", "English"),
        ("The Secret Seven", "Enid Blyton", "Hachette", "English"),
        ("Malory Towers: First Term", "Enid Blyton", "Hachette", "English"),
        ("The Magic Faraway Tree", "Enid Blyton", "Hachette", "English"),
        ("Malgudi Days", "R. K. Narayan", "Indian Thought Publications", "English"),
        ("Swami and Friends", "R. K. Narayan", "Indian Thought Publications", "English"),
        ("The Guide", "R. K. Narayan", "Indian Thought Publications", "English"),
        ("The Room on the Roof", "Ruskin Bond", "Penguin", "English"),
        ("The Blue Umbrella", "Ruskin Bond", "Rupa", "English"),
        ("Rusty Runs Away", "Ruskin Bond", "Penguin", "English"),
        ("Grandfather's Private Zoo", "Ruskin Bond", "Penguin", "English"),
        ("Angry River", "Ruskin Bond", "Rupa", "English"),
        ("The Cherry Tree", "Ruskin Bond", "Penguin", "English"),
        ("Panchatantra Stories", "Vishnu Sharma", "Rupa", "English"),
        ("Jataka Tales", "Traditional", "Rupa", "English"),
        ("Tenali Raman Stories", "Traditional", "Rupa", "English"),
        ("Akbar and Birbal Stories", "Traditional", "Rupa", "English"),
        ("Vikram and Betal", "Traditional", "Rupa", "English"),
        ("Grandma's Bag of Stories", "Sudha Murty", "Puffin", "English"),
        ("How I Taught My Grandmother to Read", "Sudha Murty", "Puffin", "English"),
        ("The Magic Drum and Other Favourite Stories", "Sudha Murty", "Puffin", "English"),
        ("The Bird with Golden Wings", "Sudha Murty", "Puffin", "English"),
        ("Gopal and the Mango Thief", "Traditional", "Rupa", "English"),
    ],
    "Telugu Literature": [
        ("Veyi Padagalu", "Viswanatha Satyanarayana", "Viswanatha Publications", "Telugu"),
        ("Maha Prasthanam", "Sri Sri", "Visalaandhra", "Telugu"),
        ("Kanyasulkam", "Gurajada Apparao", "Visalaandhra", "Telugu"),
        ("Mutyala Saralu", "Gurajada Apparao", "Visalaandhra", "Telugu"),
        ("Barrister Parvateesam", "Mokkapati Narasimha Sastry", "Navodaya", "Telugu"),
        ("Chivaraku Migiledi", "Butchi Babu", "Visalaandhra", "Telugu"),
        ("Asamardhuni Jeevayatra", "Gopichand", "Visalaandhra", "Telugu"),
        ("Amukta Malyada", "Sri Krishnadevaraya", "Telugu Academy", "Telugu"),
        ("Molla Ramayanam", "Molla", "Telugu Academy", "Telugu"),
        ("Andhra Mahabharatam, Adi Parvam", "Nannaya", "Telugu Academy", "Telugu"),
        ("Pothana Bhagavatam", "Bammera Pothana", "TTD Publications", "Telugu"),
        ("Vemana Padyalu", "Vemana", "Telugu Academy", "Telugu"),
        ("Sumati Satakam", "Baddena", "Telugu Academy", "Telugu"),
        ("Bhaskara Satakam", "Maaraya Venkatakavi", "Telugu Academy", "Telugu"),
        ("Krishna Satakam", "Traditional", "Telugu Academy", "Telugu"),
        ("Vennela Ratrulu: Chandamama Kathalu", "Chandamama Editors", "Chandamama", "Telugu"),
        ("Pakudu Rallu", "Ravuri Bharadwaja", "Visalaandhra", "Telugu"),
        ("Rajasekhara Charitramu", "Kandukuri Veeresalingam", "Telugu Academy", "Telugu"),
        ("Amaravati Kathalu", "Satyam Sankaramanchi", "Navodaya", "Telugu"),
        ("Gali Vana", "Palagummi Padmaraju", "Visalaandhra", "Telugu"),
        ("Ekaveera", "Viswanatha Satyanarayana", "Viswanatha Publications", "Telugu"),
        ("Mahaprasthanam Geethalu", "Sri Sri", "Visalaandhra", "Telugu"),
        ("Gabbilam", "Gurram Jashuva", "Visalaandhra", "Telugu"),
        ("Krishna Paksham", "Devulapalli Krishna Sastri", "Navodaya", "Telugu"),
        ("Bala Ramayanam", "Telugu Academy", "Telugu Academy", "Telugu"),
        ("Bala Bharatam", "Telugu Academy", "Telugu Academy", "Telugu"),
        ("Panchatantra Kathalu", "Paravastu Chinnaya Suri", "Telugu Academy", "Telugu"),
        ("Neeti Chandrika", "Paravastu Chinnaya Suri", "Telugu Academy", "Telugu"),
        ("Bala Vyakaranam", "Paravastu Chinnaya Suri", "Telugu Academy", "Telugu"),
        ("Telugu Samethalu", "Telugu Academy", "Telugu Academy", "Telugu"),
    ],
    "Hindi Literature": [
        ("Godaan", "Munshi Premchand", "Rajkamal", "Hindi"),
        ("Nirmala", "Munshi Premchand", "Rajkamal", "Hindi"),
        ("Gaban", "Munshi Premchand", "Rajkamal", "Hindi"),
        ("Idgah aur Anya Kahaniyan", "Munshi Premchand", "Rajkamal", "Hindi"),
        ("Mansarovar, Bhag 1", "Munshi Premchand", "Rajkamal", "Hindi"),
        ("Madhushala", "Harivansh Rai Bachchan", "Rajpal", "Hindi"),
        ("Rashmirathi", "Ramdhari Singh Dinkar", "Lokbharti", "Hindi"),
        ("Kamayani", "Jaishankar Prasad", "Lokbharti", "Hindi"),
        ("Chandrakanta", "Devaki Nandan Khatri", "Rajkamal", "Hindi"),
        ("Panchatantra ki Kahaniyan", "Vishnu Sharma", "Rajpal", "Hindi"),
        ("Akbar Birbal ke Kisse", "Traditional", "Rajpal", "Hindi"),
        ("Hindi Vyakaran Bodh", "Vasudevnandan Prasad", "Bharati Bhawan", "Hindi"),
    ],
    "Biographies": [
        ("Wings of Fire", "A. P. J. Abdul Kalam", "Universities Press", "English"),
        ("Ignited Minds", "A. P. J. Abdul Kalam", "Penguin", "English"),
        ("The Story of My Experiments with Truth", "M. K. Gandhi", "Navajivan", "English"),
        ("The Discovery of India", "Jawaharlal Nehru", "Penguin", "English"),
        ("Letters from a Father to His Daughter", "Jawaharlal Nehru", "Puffin", "English"),
        ("The Diary of a Young Girl", "Anne Frank", "Penguin", "English"),
        ("The Story of My Life", "Helen Keller", "Penguin", "English"),
        ("Long Walk to Freedom", "Nelson Mandela", "Abacus", "English"),
        ("Playing It My Way", "Sachin Tendulkar", "Hodder", "English"),
        ("Unbreakable", "M. C. Mary Kom", "HarperCollins", "English"),
        ("Swami Vivekananda: A Biography", "Swami Nikhilananda", "Advaita Ashrama", "English"),
        ("Srinivasa Ramanujan: The Man Who Knew Infinity", "Robert Kanigel", "Penguin", "English"),
        ("C. V. Raman: A Biography", "Uma Parameswaran", "Penguin", "English"),
        ("Alluri Sitarama Raju", "National Book Trust", "National Book Trust", "English"),
        ("Potti Sriramulu", "National Book Trust", "National Book Trust", "English"),
        ("Sarojini Naidu", "National Book Trust", "National Book Trust", "English"),
        ("Bhagat Singh", "National Book Trust", "National Book Trust", "English"),
        ("Rani Lakshmibai", "National Book Trust", "National Book Trust", "English"),
        ("Netaji Subhas Chandra Bose", "National Book Trust", "National Book Trust", "English"),
        ("Dr. B. R. Ambedkar", "National Book Trust", "National Book Trust", "English"),
        ("Marie Curie", "National Book Trust", "National Book Trust", "English"),
        ("Albert Einstein", "National Book Trust", "National Book Trust", "English"),
        ("Isaac Newton", "National Book Trust", "National Book Trust", "English"),
        ("Thomas Edison", "National Book Trust", "National Book Trust", "English"),
    ],
    "Science (Popular)": [
        ("A Brief History of Time", "Stephen Hawking", "Bantam", "English"),
        ("Cosmos", "Carl Sagan", "Random House", "English"),
        ("The Selfish Gene", "Richard Dawkins", "Oxford", "English"),
        ("Surely You're Joking, Mr. Feynman!", "Richard Feynman", "Norton", "English"),
        ("Six Easy Pieces", "Richard Feynman", "Basic Books", "English"),
        ("The Magic of Reality", "Richard Dawkins", "Bantam", "English"),
        ("A Short History of Nearly Everything", "Bill Bryson", "Black Swan", "English"),
        ("The Way Things Work Now", "David Macaulay", "Dorling Kindersley", "English"),
        ("Silent Spring", "Rachel Carson", "Penguin", "English"),
        ("The Origin of Species", "Charles Darwin", "Penguin", "English"),
    ],
    "Maths (Popular)": [
        ("The Man Who Counted", "Malba Tahan", "Norton", "English"),
        ("The Number Devil", "Hans Magnus Enzensberger", "Granta", "English"),
        ("Vedic Mathematics", "Bharati Krishna Tirtha", "Motilal Banarsidass", "English"),
        ("Puzzles to Puzzle You", "Shakuntala Devi", "Orient", "English"),
        ("Figuring: The Joy of Numbers", "Shakuntala Devi", "Orient", "English"),
        ("Fermat's Last Theorem", "Simon Singh", "Fourth Estate", "English"),
        ("The Code Book", "Simon Singh", "Fourth Estate", "English"),
    ],
    "Comics and Picture Books": [(f"Amar Chitra Katha: {t}", "Anant Pai (ed.)", "Amar Chitra Katha", "English") for t in [
        "Krishna", "Rama", "Hanuman", "Ganesha", "Shivaji", "Rana Pratap", "Tenali Raman", "Birbal the Wise", "Ashoka",
        "Chanakya", "Harischandra", "Savitri", "Nala Damayanti", "Abhimanyu", "Karna", "Bhishma", "Ekalavya", "Prahlad",
        "Dhruva", "Vivekananda", "Kalidasa", "Aryabhata", "Rani of Jhansi", "Sri Krishnadevaraya", "Buddha", "Mahavira",
        "Guru Nanak", "Kabir", "Tukaram", "Mirabai", "Panchatantra: The Jackal and the Drum", "Jataka Tales: The Monkey King",
        "Vikram and Vetal", "The Pandavas in Hiding", "Sati and Shiva", "Nachiketa", "Raja Raja Chola", "Rani Rudrama Devi",
        "Pothana", "Vemana", "Alluri Sitarama Raju", "Kittur Chennamma", "Tansen", "Sukhdev", "Bhagat Singh", "Tagore",
    ]] + [(f"Tinkle Digest No. {n}", "Tinkle Editors", "Tinkle", "English") for n in range(101, 141)]
      + [("Chandamama Kathalu, Volume " + str(n), "Chandamama Editors", "Chandamama", "Telugu") for n in range(1, 21)],
    "General Knowledge": [
        ("Manorama Yearbook 2026", "Malayala Manorama", "Malayala Manorama", "English"),
        ("Lucent's General Knowledge", "Lucent Editors", "Lucent", "English"),
        ("Pratiyogita Darpan Annual", "Upkar Editors", "Upkar", "English"),
        ("India Year Book 2026", "Publications Division", "Publications Division", "English"),
        ("Guinness World Records 2026", "Guinness World Records", "Guinness", "English"),
        ("Children's Knowledge Bank, Volume 1", "Pustak Mahal", "Pustak Mahal", "English"),
        ("Children's Knowledge Bank, Volume 2", "Pustak Mahal", "Pustak Mahal", "English"),
        ("Children's Knowledge Bank, Volume 3", "Pustak Mahal", "Pustak Mahal", "English"),
        ("Children's Knowledge Bank, Volume 4", "Pustak Mahal", "Pustak Mahal", "English"),
        ("Children's Knowledge Bank, Volume 5", "Pustak Mahal", "Pustak Mahal", "English"),
        ("Children's Knowledge Bank, Volume 6", "Pustak Mahal", "Pustak Mahal", "English"),
    ],
    "Dictionaries": [
        ("Oxford Advanced Learner's Dictionary", "A. S. Hornby", "Oxford", "English"),
        ("Oxford Student's Dictionary", "Oxford Editors", "Oxford", "English"),
        ("Collins English Dictionary", "Collins Editors", "Collins", "English"),
        ("Roget's Thesaurus", "Peter Mark Roget", "Penguin", "English"),
        ("Telugu-English Dictionary", "C. P. Brown", "Asian Educational Services", "Telugu"),
        ("English-Telugu Dictionary", "P. Sankaranarayana", "Asian Educational Services", "Telugu"),
        ("Hindi-English Dictionary", "Hardev Bahri", "Rajpal", "Hindi"),
        ("Oxford Picture Dictionary", "Oxford Editors", "Oxford", "English"),
        ("Dictionary of Science", "Oxford Editors", "Oxford", "English"),
        ("Dictionary of Mathematics", "Oxford Editors", "Oxford", "English"),
    ],
    "Research and Reference": [
        ("Britannica Children's Encyclopedia, Volume " + str(n), "Encyclopaedia Britannica", "Britannica", "English") for n in range(1, 13)
    ] + [
        ("Atlas of India", "Oxford Editors", "Oxford", "English"),
        ("Oxford School Atlas", "Oxford Editors", "Oxford", "English"),
        ("Andhra Pradesh District Gazetteer: Krishna", "Government of Andhra Pradesh", "Government Press", "English"),
        ("Research Methodology", "C. R. Kothari", "New Age", "English"),
        ("How to Write a Science Project", "National Book Trust", "National Book Trust", "English"),
        ("Science Fair Projects Handbook", "Dorling Kindersley", "Dorling Kindersley", "English"),
        ("History of Andhra Pradesh", "P. Raghunadha Rao", "Sterling", "English"),
        ("India's Struggle for Independence", "Bipan Chandra", "Penguin", "English"),
        ("Ancient India", "R. S. Sharma", "Oxford", "English"),
        ("Medieval India", "Satish Chandra", "Orient BlackSwan", "English"),
        ("Indian Polity", "M. Laxmikanth", "McGraw Hill", "English"),
        ("Certificate Physical and Human Geography", "G. C. Leong", "Oxford", "English"),
    ],
}

GRADES = ["LKG", "UKG"] + [f"Class {n}" for n in range(1, 11)]
SUBJECTS = {
    "LKG": ["Rhymes", "English", "Telugu", "Numbers", "Drawing"], "UKG": ["Rhymes", "English", "Telugu", "Numbers", "Drawing"],
    **{f"Class {n}": ["Telugu", "English", "Hindi", "Mathematics", "Environmental Studies"] for n in range(1, 6)},
    **{f"Class {n}": ["Telugu", "English", "Hindi", "Mathematics", "Physical Science", "Biological Science", "Social Studies", "Computer Science"] for n in range(6, 11)},
}
PUBLISHERS = ["S. Chand", "Arihant", "MTG", "Oxford", "Pearson", "Full Marks", "Navneet", "Vikram", "Ratna Sagar", "Madhubun"]
IIT_TOPICS = {
    "Physics": ["Motion", "Force and Laws of Motion", "Work and Energy", "Gravitation", "Sound", "Light", "Electricity",
                "Magnetism", "Heat", "Pressure", "Waves", "Measurements"],
    "Chemistry": ["Matter Around Us", "Atoms and Molecules", "Structure of the Atom", "Chemical Reactions",
                  "Acids, Bases and Salts", "Metals and Non-metals", "Carbon Compounds", "Periodic Table", "Mole Concept"],
    "Mathematics": ["Number Systems", "Polynomials", "Linear Equations", "Quadratic Equations", "Triangles",
                    "Coordinate Geometry", "Trigonometry", "Mensuration", "Statistics", "Probability", "Progressions", "Circles"],
    "Biology": ["Cell Structure", "Tissues", "Life Processes", "Heredity", "Human Body", "Plant Kingdom", "Ecosystems"],
}
STORY_THEMES = ["the River", "the Banyan Tree", "the Lost Kite", "the Clever Crow", "the Brave Elephant", "the Moonlit Village",
                "the Hidden Temple", "the Rain Festival", "the Magic Pot", "the Kind Farmer", "the Little Fisherman",
                "the Monsoon", "the Old Lighthouse", "the Paper Boat", "the Wise Parrot", "the Golden Deer", "the Peacock",
                "the Mango Grove", "the Night Train", "the Talking Tortoise", "the Honest Woodcutter", "the Silver Bell",
                "the Starry Sky", "the Village Fair", "the Clay Toys"]
SCIENCE_TOPICS = ["Plants", "Animals", "the Human Body", "Space", "the Weather", "Rocks and Soil", "Water", "Energy",
                  "Machines", "Electricity", "Magnets", "Light", "Sound", "Insects", "Birds", "Oceans", "Forests",
                  "Volcanoes", "Dinosaurs", "Robots", "Computers", "Inventions", "Our Environment", "Recycling", "the Solar System",
                  "Microbes", "Chemistry at Home", "Simple Experiments", "Health and Hygiene", "Food and Nutrition"]
SKILLS = ["Handwriting Practice", "Spelling Practice", "Grammar Practice", "Reading Comprehension", "Essay Writing",
          "Letter Writing", "Mental Maths", "Drawing and Colouring", "Craft Activities", "Moral Values", "Yoga for Children",
          "Quiz Time", "Puzzles and Riddles", "Map Work", "Cursive Writing"]


def _catalogue() -> list[tuple[str, str, str, str, str]]:
    out: list[tuple[str, str, str, str, str]] = []
    for cat, rows in REAL.items():
        out += [(t, a, p, lang, cat) for t, a, p, lang in rows]
    # State textbooks and workbooks for every class and subject
    for g in GRADES:
        for s in SUBJECTS[g]:
            lang = "Telugu" if s == "Telugu" else ("Hindi" if s == "Hindi" else "English")
            out.append((f"{s} Textbook, {g}", "SCERT Andhra Pradesh", "Government of Andhra Pradesh", lang, "State Textbooks"))
            out.append((f"{s} Teacher's Handbook, {g}", "SCERT Andhra Pradesh", "Government of Andhra Pradesh", lang, "State Textbooks"))
            for i, pub in enumerate(PUBLISHERS[:6]):
                out.append((f"{s} Practice Workbook, {g}, Book {i + 1}", f"{pub} Editorial Team", pub, lang, "Workbooks and Guides"))
            out.append((f"{s} Question Bank, {g}", "Full Marks Editorial Team", "Full Marks", lang, "Workbooks and Guides"))
        out.append((f"Skill Builder, {g}", "Navneet Editorial Team", "Navneet", "English", "Workbooks and Guides"))
    for n in range(6, 11):
        for s in ["Mathematics", "Science", "Social Science", "English"]:
            out.append((f"NCERT {s}, Class {n}", "NCERT", "NCERT", "English", "NCERT Textbooks"))
            out.append((f"NCERT Exemplar Problems: {s}, Class {n}", "NCERT", "NCERT", "English", "NCERT Textbooks"))
    # IIT foundation topic books by class and publisher
    for n in range(6, 11):
        for subj, topics in IIT_TOPICS.items():
            for pub in ["MTG", "Arihant", "Brilliant Tutorials", "Disha", "S. Chand"]:
                out.append((f"IIT Foundation {subj}, Class {n} ({pub})", f"{pub} Editorial Team", pub, "English", "IIT / JEE Foundation"))
            for t in topics:
                out.append((f"{t}: Foundation Practice, Class {n}", "Pinnacle Foundation Series", "Pinnacle", "English", "IIT / JEE Foundation"))
    # Graded story readers
    for lvl in range(1, 11):
        for th in STORY_THEMES:
            out.append((f"The Story of {th} (Reader Level {lvl})", "Graded Readers Series", "Pratham Books", "English", "Stories and Fiction"))
    for th in STORY_THEMES:
        out.append((f"Telugu Kathalu: {th}", "Bala Sahityam Series", "Telugu Academy", "Telugu", "Telugu Literature"))
        out.append((f"Hindi Kahani: {th}", "Bal Sahitya Series", "National Book Trust", "Hindi", "Hindi Literature"))
        out.append((f"Neeti Kathalu: {th}", "Chinnari Kathalu Series", "Visalaandhra", "Telugu", "Telugu Literature"))
        out.append((f"Picture Book: {th}", "Read Aloud Series", "Tulika", "English", "Comics and Picture Books"))
    # Science and activity books
    for t in SCIENCE_TOPICS:
        out.append((f"Let's Explore {t}", "Science Explorer Series", "Dorling Kindersley", "English", "Science (Popular)"))
        out.append((f"My First Book of {t}", "Young Learners Series", "Pegasus", "English", "Science (Popular)"))
        out.append((f"{t}: Questions and Answers", "Knowledge Series", "Om Books", "English", "General Knowledge"))
        out.append((f"Experiments with {t}", "Hands-on Science Series", "Vigyan Prasar", "English", "Science (Popular)"))
        out.append((f"Encyclopedia of {t}", "Children's Encyclopedia Series", "Om Books", "English", "Research and Reference"))
    for sk in SKILLS:
        for b in range(1, 11):
            out.append((f"{sk}, Book {b}", "Activity Series", "Pegasus", "English", "Activity Books"))
    # de-duplicate titles, keep order
    seen, uniq = set(), []
    for row in out:
        if row[0] not in seen:
            seen.add(row[0])
            uniq.append(row)
    return uniq


def seed_library(db) -> dict:
    """Load the starter catalogue in a few bulk inserts (light enough to run on the small server after it starts)."""
    from datetime import datetime, timezone
    from sqlalchemy import insert
    if db.scalar(select(SystemSetting).where(SystemSetting.key == FLAG)):
        return {"skipped": True}
    now = datetime.now(timezone.utc)
    have = {t for (t,) in db.execute(select(Book.title))}
    rows = []
    for i, (title, author, pub, lang, cat) in enumerate(_catalogue()):
        if title in have:
            continue
        rows.append({"isbn": "", "title": title, "author": author, "publisher": pub, "category": cat, "language": lang,
                     "total_copies": COPIES, "available_copies": COPIES, "shelf": f"{cat[:3].upper()}-{(i % 40) + 1:02d}",
                     "created_at": now, "updated_at": now, "is_archived": False})
    for k in range(0, len(rows), 500):
        db.execute(insert(Book), rows[k:k + 500])
    db.flush()
    used = {a for (a,) in db.execute(select(BookCopy.accession_no))}
    next_no = 1
    copies = []
    counts = dict(db.execute(select(BookCopy.book_id, func.count()).group_by(BookCopy.book_id)).all())
    for bid, total in db.execute(select(Book.id, Book.total_copies).where(Book.is_archived.is_(False)).order_by(Book.id)):
        for _ in range(max(0, (total or 0) - counts.get(bid, 0))):
            while f"MHS-{next_no:05d}" in used:
                next_no += 1
            copies.append({"book_id": bid, "accession_no": f"MHS-{next_no:05d}", "status": "available",
                           "created_at": now, "updated_at": now, "is_archived": False})
            next_no += 1
    for k in range(0, len(copies), 1000):
        db.execute(insert(BookCopy), copies[k:k + 1000])
    db.add(SystemSetting(key=FLAG, value={"books": len(rows), "copies": len(copies)}, description="Starter library catalogue loaded"))
    db.commit()
    return {"books": len(rows), "copies": len(copies)}
