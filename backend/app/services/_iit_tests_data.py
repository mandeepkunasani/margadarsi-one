"""Questions for the ten IIT Foundation online tests set up on 25 Dec 2026 (section id, subject id, faculty staff id, title, questions)."""
P, C, M = 17, 16, 18
T = [
 (51, P, 203, "Class 8 IIT Physics: Force and Pressure", [
  ("SI unit of pressure is", ["Newton", "Pascal", "Joule", "Watt"], 1, "Pressure"),
  ("A force of 20 N acts on 4 m². The pressure is", ["80 Pa", "5 Pa", "24 Pa", "16 Pa"], 1, "Pressure"),
  ("Friction always acts", ["Along the motion", "Opposite to relative motion", "Upwards", "Perpendicular to surface"], 1, "Friction"),
  ("Liquid pressure at a depth increases with", ["Depth", "Area of the vessel", "Shape of the vessel", "Volume only"], 0, "Fluid pressure"),
  ("Which is a non-contact force?", ["Muscular force", "Friction", "Magnetic force", "Tension"], 2, "Forces")]),
 (51, C, 205, "Class 8 IIT Chemistry: Atoms and Molecules", [
  ("The atomicity of ozone is", ["1", "2", "3", "4"], 2, "Atomicity"),
  ("Molar mass of H2O is", ["16 g/mol", "18 g/mol", "20 g/mol", "10 g/mol"], 1, "Mole concept"),
  ("Which is a compound?", ["Oxygen", "Sodium chloride", "Iron", "Neon"], 1, "Matter"),
  ("Symbol of potassium is", ["P", "Po", "K", "Pt"], 2, "Symbols"),
  ("1 mole contains how many particles?", ["6.022 × 10²³", "3.011 × 10²³", "6.022 × 10²²", "1.6 × 10⁻¹⁹"], 0, "Mole concept")]),
 (51, M, 197, "Class 8 IIT Maths: Exponents and Squares", [
  ("(2³)² equals", ["32", "64", "12", "128"], 1, "Exponents"),
  ("√1764 is", ["42", "44", "38", "48"], 0, "Square roots"),
  ("5⁰ + 3⁻¹ equals", ["1/3", "4/3", "8/3", "0"], 1, "Exponents"),
  ("Which is a perfect square?", ["2025", "2026", "2027", "2028"], 0, "Squares"),
  ("The cube of 1.2 is", ["1.44", "1.728", "3.6", "1.2"], 1, "Cubes")]),
 (52, P, 201, "Class 9 IIT Physics: Motion", [
  ("A car goes from 0 to 20 m/s in 5 s. Its acceleration is", ["4 m/s²", "100 m/s²", "25 m/s²", "0.25 m/s²"], 0, "Acceleration"),
  ("Slope of a distance–time graph gives", ["Acceleration", "Speed", "Displacement", "Force"], 1, "Graphs"),
  ("Area under a velocity–time graph gives", ["Acceleration", "Displacement", "Speed", "Jerk"], 1, "Graphs"),
  ("A body moving in a circle at constant speed has", ["Zero acceleration", "Constant velocity", "Changing velocity", "No force"], 2, "Circular motion"),
  ("v² − u² equals", ["2as", "at", "ut + ½at²", "as"], 0, "Equations of motion")]),
 (52, C, 206, "Class 9 IIT Chemistry: Structure of the Atom", [
  ("The neutron was discovered by", ["Thomson", "Rutherford", "Chadwick", "Bohr"], 2, "Discoveries"),
  ("Electronic configuration of sodium (Z = 11)", ["2, 8, 1", "2, 9", "2, 8, 2", "2, 1, 8"], 0, "Configuration"),
  ("Isotopes have the same", ["Mass number", "Number of neutrons", "Atomic number", "Physical properties"], 2, "Isotopes"),
  ("Valency of chlorine is", ["1", "2", "3", "7"], 0, "Valency"),
  ("Maximum electrons in the M shell", ["8", "18", "32", "2"], 1, "Shells")]),
 (52, M, 198, "Class 9 IIT Maths: Polynomials", [
  ("Degree of 5x³ − 2x + 7 is", ["1", "2", "3", "7"], 2, "Degree"),
  ("If p(x) = x² − 3x + 2, p(1) is", ["0", "1", "2", "6"], 0, "Value of polynomial"),
  ("(x + y)² − (x − y)² equals", ["2xy", "4xy", "x² + y²", "0"], 1, "Identities"),
  ("A zero of 2x − 6 is", ["−3", "3", "6", "2"], 1, "Zeros"),
  ("101 × 99 equals", ["9999", "10001", "9899", "10099"], 0, "Identities")]),
 (53, P, 202, "Class 10 IIT Physics: Electricity", [
  ("Resistance of a wire doubles when its length", ["Is halved", "Is doubled", "Stays same", "Is tripled"], 1, "Resistance"),
  ("Three 6 Ω resistors in parallel give", ["18 Ω", "2 Ω", "3 Ω", "6 Ω"], 1, "Combinations"),
  ("Power of a 220 V, 5 A heater is", ["44 W", "1100 W", "225 W", "1.1 W"], 1, "Power"),
  ("1 kWh equals", ["3.6 × 10⁶ J", "3.6 × 10³ J", "1000 J", "36 J"], 0, "Energy"),
  ("Ohm's law holds when", ["Temperature is constant", "Current is zero", "Voltage is zero", "Always"], 0, "Ohm's law")]),
 (53, C, 207, "Class 10 IIT Chemistry: Acids, Bases and Salts", [
  ("pH of a neutral solution at 25 °C is", ["0", "7", "14", "1"], 1, "pH"),
  ("Baking soda is", ["Na2CO3", "NaHCO3", "NaCl", "NaOH"], 1, "Salts"),
  ("Acids turn blue litmus", ["Red", "Green", "Yellow", "Stay blue"], 0, "Indicators"),
  ("Plaster of Paris is", ["CaSO4·2H2O", "CaSO4·½H2O", "CaCO3", "CaO"], 1, "Salts"),
  ("Acid + base gives", ["Salt + water", "Only salt", "Only water", "Gas"], 0, "Neutralisation")]),
 (53, M, 199, "Class 10 IIT Maths: Quadratic Equations", [
  ("Roots of x² − 5x + 6 = 0", ["2, 3", "−2, −3", "1, 6", "−1, 6"], 0, "Roots"),
  ("Discriminant of 2x² + 3x + 1 is", ["1", "17", "−1", "9"], 0, "Discriminant"),
  ("If roots are equal, the discriminant is", ["Positive", "Negative", "Zero", "One"], 2, "Nature of roots"),
  ("Sum of roots of x² − 7x + 10 = 0", ["7", "−7", "10", "3"], 0, "Sum and product"),
  ("Product of roots of 3x² − 6x + 9 = 0", ["3", "2", "−3", "9"], 0, "Sum and product")]),
 (50, M, 200, "Class 7 IIT Maths: Integers and Fractions", [
  ("(−8) × (−5) equals", ["−40", "40", "13", "−13"], 1, "Integers"),
  ("3/4 + 5/8 equals", ["8/12", "11/8", "15/32", "1"], 1, "Fractions"),
  ("(−36) ÷ 4 equals", ["9", "−9", "−32", "32"], 1, "Integers"),
  ("2/3 of 27 is", ["9", "18", "24", "6"], 1, "Fractions"),
  ("Which is the largest?", ["3/5", "5/8", "7/10", "2/3"], 2, "Comparing fractions")]),
]
