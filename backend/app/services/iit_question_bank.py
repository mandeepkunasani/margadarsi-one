"""Question generator for IIT Foundation online tests (Classes 7–10, Physics, Chemistry, Mathematics).
Each template makes one multiple-choice question with worked-out numbers, the right answer and three wrong ones."""
import math
import random
from fractions import Fraction

G = 10  # g in m/s², as in IIT Foundation books


def _opts(rnd: random.Random, right, wrong: list, fmt=str):
    seen, out = {fmt(right)}, [fmt(right)]
    for w in wrong:
        f = fmt(w)
        if f not in seen and len(out) < 4:
            seen.add(f); out.append(f)
    k = 2
    while len(out) < 4:  # top up with nearby values
        cand = right * k + (k - 1) if isinstance(right, (int, float, Fraction)) else f"{right} ({k})"
        f = fmt(cand)
        if f not in seen:
            seen.add(f); out.append(f)
        k += 1
    rnd.shuffle(out)
    return out, out.index(fmt(right))


def num(x):
    if isinstance(x, Fraction):
        return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"
    if isinstance(x, float):
        return f"{x:g}"
    return str(x)


def q(rnd, text, right, wrong, topic, unit=""):
    fmt = (lambda v: f"{num(v)} {unit}".strip())
    o, a = _opts(rnd, right, wrong, fmt)
    return (text, o, a, topic)


def fixed(rnd, text, right, wrongs, topic, spare=("None of these", "Cannot be found", "All of these")):
    o = [right]
    for w in list(wrongs) + list(spare):
        if w not in o and len(o) < 4:
            o.append(w)
    rnd.shuffle(o)
    return (text, o, o.index(right), topic)


# ─────────────── Physics ───────────────
def p_speed(r):
    v, t = r.choice([5, 10, 15, 20, 25]), r.choice([4, 6, 8, 12])
    return q(r, f"A cyclist covers {v * t} m in {t} s at a steady speed. Speed is", v, [v * 2, t, v * t // 2], "Speed", "m/s")


def p_density(r):
    d, v = r.choice([2, 4, 5, 8, 11]), r.choice([10, 20, 25, 50])
    return q(r, f"A block of mass {d * v} g has a volume of {v} cm³. Its density is", d, [d * v, v // 5 or 1, d + 1], "Density", "g/cm³")


def p_pressure(r):
    p, a = r.choice([50, 100, 200, 250, 400]), r.choice([2, 4, 5, 10])
    return q(r, f"A force of {p * a} N acts on an area of {a} m². The pressure is", p, [p * a * a, a, p // 2], "Pressure", "Pa")


def p_weight(r):
    m = r.choice([5, 12, 30, 45, 60])
    return q(r, f"Weight of a {m} kg body on Earth (g = 10 m/s²) is", m * G, [m, m * G // 6 or 1, m + G], "Weight", "N")


def p_work(r):
    f, d = r.choice([10, 20, 25, 40, 50]), r.choice([2, 3, 5, 8])
    return q(r, f"A force of {f} N moves a box {d} m along its direction. Work done is", f * d, [f + d, f // d if f % d == 0 else f * 2, f * d * 2], "Work", "J")


def p_power(r):
    w, t = r.choice([600, 1200, 1800, 2400]), r.choice([10, 20, 30, 60])
    return q(r, f"A motor does {w} J of work in {t} s. Its power is", w // t, [w * t, w // (t * 2) or 1, w // t + 10], "Power", "W")


def p_temp(r):
    c = r.choice([0, 27, 37, 100, -73])
    return q(r, f"{c} °C on the Kelvin scale is", c + 273, [c - 273, c + 100, 273 - c if c else 373], "Temperature", "K")


def p_freq(r):
    t = r.choice([Fraction(1, 2), Fraction(1, 4), Fraction(1, 5), 2, 4])
    return q(r, f"A pendulum takes {num(t)} s for one oscillation. Its frequency is", 1 / Fraction(t), [Fraction(t), Fraction(t) * 2, 1 / Fraction(t) + 1], "Oscillations", "Hz")


def p_reflect(r):
    i = r.choice([20, 30, 35, 45, 60])
    return q(r, f"A ray strikes a plane mirror at an angle of incidence of {i}°. The angle between the incident and reflected rays is", 2 * i, [i, 90 - i, 180 - i], "Reflection", "°")


def p_fma(r):
    m, a = r.choice([2, 5, 10, 20]), r.choice([2, 3, 4, 6])
    return q(r, f"A force gives a {m} kg trolley an acceleration of {a} m/s². The force is", m * a, [m + a, m * a * 2, m // a if m % a == 0 else m * a + 2], "Newton's second law", "N")


def p_charge(r):
    i, t = r.choice([2, 3, 5]), r.choice([10, 20, 60])
    return q(r, f"A current of {i} A flows for {t} s. Charge passed is", i * t, [i + t, t // i if t % i == 0 else i * t * 2, i * t * 10], "Electric charge", "C")


def p_wave(r):
    f, l = r.choice([100, 200, 250, 500]), r.choice([2, 3, Fraction(1, 2)])
    return q(r, f"A sound of frequency {f} Hz has a wavelength of {num(l)} m. Its speed is", f * Fraction(l), [f, Fraction(f) / Fraction(l), f * Fraction(l) * 2], "Waves", "m/s")


def p_vuat(r):
    u, a, t = r.choice([0, 2, 5, 10]), r.choice([2, 3, 4]), r.choice([3, 5, 10])
    return q(r, f"A car starts at {u} m/s and accelerates at {a} m/s² for {t} s. Its final velocity is", u + a * t, [u + a, a * t, u * t + a], "Equations of motion", "m/s")


def p_suat(r):
    a, t = r.choice([2, 4, 6]), r.choice([2, 4, 5, 10])
    return q(r, f"A body starts from rest with acceleration {a} m/s². Distance covered in {t} s is", a * t * t // 2, [a * t, a * t * t, a * t // 2 or 1], "Equations of motion", "m")


def p_momentum(r):
    m, v = r.choice([2, 5, 50, 1000]), r.choice([3, 4, 10, 20])
    return q(r, f"Momentum of a {m} kg body moving at {v} m/s is", m * v, [m + v, m * v * v, m * v // 2], "Momentum", "kg m/s")


def p_ke(r):
    m, v = r.choice([2, 4, 10, 20]), r.choice([2, 4, 5, 10])
    return q(r, f"Kinetic energy of a {m} kg ball moving at {v} m/s is", m * v * v // 2, [m * v, m * v * v, m * v // 2], "Kinetic energy", "J")


def p_pe(r):
    m, h = r.choice([2, 5, 10, 20]), r.choice([3, 5, 10])
    return q(r, f"A {m} kg mass is lifted {h} m (g = 10 m/s²). Gain in potential energy is", m * G * h, [m * h, m * G, m * G * h * 2], "Potential energy", "J")


def p_moon(r):
    w = r.choice([60, 120, 300, 600])
    return q(r, f"A body weighs {w} N on Earth. On the Moon (gravity 1/6 of Earth) it weighs about", w // 6, [w, w * 6, w // 3], "Gravitation", "N")


def p_ohm(r):
    i, R = r.choice([2, 3, 5]), r.choice([4, 10, 12, 22])
    return q(r, f"A current of {i} A flows through a {R} Ω resistor. The potential difference across it is", i * R, [Fraction(R, i), i + R, i * R * 2], "Ohm's law", "V")


def p_series(r):
    a, b, c = r.choice([2, 3, 4]), r.choice([5, 6]), r.choice([8, 10])
    return q(r, f"Resistors of {a} Ω, {b} Ω and {c} Ω are joined in series. The total resistance is", a + b + c, [Fraction(1, 1) / (Fraction(1, a) + Fraction(1, b) + Fraction(1, c)), a * b * c, (a + b + c) * 2], "Resistors", "Ω")


def p_parallel(r):
    R, n = r.choice([6, 12, 24, 30]), r.choice([2, 3])
    return q(r, f"{n} identical {R} Ω resistors are joined in parallel. The equivalent resistance is", Fraction(R, n), [R * n, R, Fraction(R, n * 2)], "Resistors", "Ω")


def p_epower(r):
    v, i = r.choice([220, 230, 12]), r.choice([2, 5, 10])
    return q(r, f"An appliance draws {i} A at {v} V. Its power is", v * i, [v + i, Fraction(v, i), v * i * 2], "Electric power", "W")


def p_kwh(r):
    w, h, rate = r.choice([100, 500, 1000, 2000]), r.choice([2, 4, 5, 10]), r.choice([5, 6, 8])
    units = Fraction(w * h, 1000)
    return q(r, f"A {w} W heater runs {h} hours. At Rs. {rate} per unit (kWh) the cost is Rs.", units * rate, [w * h * rate, units, units * rate * 10], "Electrical energy")


def p_joule(r):
    i, R, t = r.choice([1, 2, 3]), r.choice([5, 10, 20]), r.choice([10, 30, 60])
    return q(r, f"Heat produced when {i} A flows through {R} Ω for {t} s (H = I²Rt) is", i * i * R * t, [i * R * t, i * i * R, i * R * t * 2], "Heating effect", "J")


def p_mirror(r):
    R = r.choice([20, 30, 40, 50, 60])
    return q(r, f"A concave mirror has a radius of curvature of {R} cm. Its focal length is", R // 2, [R, R * 2, R // 4], "Spherical mirrors", "cm")


def p_lens(r):
    f = r.choice([Fraction(1, 4), Fraction(1, 2), Fraction(1, 5), Fraction(2, 5)])
    return q(r, f"Power of a convex lens of focal length {num(f * 100)} cm is", 1 / f, [f, 1 / f * 2, 1 / f + 1], "Lenses", "D")


def p_mag(r):
    h, m = r.choice([2, 3, 4, 5]), r.choice([2, 3, 4])
    return q(r, f"An object {h} cm tall gives an image {h * m} cm tall. The magnification is", m, [Fraction(1, m), h * m, m + h], "Magnification")


def p_refr(r):
    n = r.choice([Fraction(3, 2), Fraction(4, 3), 2])
    return q(r, f"Light travels at 3 × 10⁸ m/s in air. In a medium of refractive index {num(n)} its speed (×10⁸ m/s) is", 3 / Fraction(n), [3 * Fraction(n), Fraction(n), 3], "Refraction")


PHYSICS = {7: [p_speed, p_density, p_pressure, p_weight, p_work, p_temp, p_freq, p_reflect, p_charge, p_fma],
           8: [p_fma, p_pressure, p_density, p_work, p_power, p_wave, p_freq, p_charge, p_reflect, p_weight],
           9: [p_vuat, p_suat, p_momentum, p_fma, p_moon, p_ke, p_pe, p_power, p_wave, p_work],
           10: [p_ohm, p_series, p_parallel, p_epower, p_kwh, p_joule, p_mirror, p_lens, p_mag, p_refr]}

# ─────────────── Chemistry ───────────────
EL = [(1, "H", "Hydrogen", 1), (2, "He", "Helium", 4), (3, "Li", "Lithium", 7), (4, "Be", "Beryllium", 9), (5, "B", "Boron", 11),
      (6, "C", "Carbon", 12), (7, "N", "Nitrogen", 14), (8, "O", "Oxygen", 16), (9, "F", "Fluorine", 19), (10, "Ne", "Neon", 20),
      (11, "Na", "Sodium", 23), (12, "Mg", "Magnesium", 24), (13, "Al", "Aluminium", 27), (14, "Si", "Silicon", 28),
      (15, "P", "Phosphorus", 31), (16, "S", "Sulphur", 32), (17, "Cl", "Chlorine", 35), (18, "Ar", "Argon", 40),
      (19, "K", "Potassium", 39), (20, "Ca", "Calcium", 40)]
COMP = [("H₂O", 18), ("CO₂", 44), ("NaCl", 58), ("CaCO₃", 100), ("H₂SO₄", 98), ("NH₃", 17), ("CH₄", 16), ("NaOH", 40),
        ("HCl", 36), ("MgO", 40), ("Al₂O₃", 102), ("C₆H₁₂O₆", 180), ("HNO₃", 63), ("CaO", 56)]


def _config(z):
    out, left = [], z
    for cap in (2, 8, 8, 2):
        if left <= 0:
            break
        out.append(min(cap, left)); left -= min(cap, left)
    return out


def c_symbol(r):
    z, s, n, _ = r.choice(EL[2:])
    others = [e[1] for e in EL if e[1] != s]
    return fixed(r, f"The symbol of {n} is", s, r.sample(others, 3), "Symbols")


def c_molar(r):
    f, m = r.choice(COMP)
    return q(r, f"Molar mass of {f} is", m, [m + 2, m - 1, m * 2], "Molar mass", "g/mol")


def c_moles(r):
    f, m = r.choice(COMP)
    k = r.choice([Fraction(1, 2), 2, 3, 5])
    return q(r, f"How many moles are there in {num(m * Fraction(k))} g of {f}?", Fraction(k), [Fraction(k) * 2, Fraction(k) / 2, Fraction(k) + 1], "Mole concept", "mol")


def c_particles(r):
    k = r.choice([Fraction(1, 2), 2, 3, Fraction(1, 4)])
    right = Fraction(k) * Fraction(6022, 1000)
    return fixed(r, f"{num(k)} mole of a substance contains how many particles?", f"{float(right):.3g} × 10²³",
                 [f"{float(right * 2):.3g} × 10²³", f"{float(right):.3g} × 10²²", f"{float(right / 2):.3g} × 10²³"], "Avogadro number")


def c_npe(r):
    z, s, n, a = r.choice(EL[2:])
    return q(r, f"An atom of {n} has atomic number {z} and mass number {a}. Number of neutrons is", a - z, [z, a, a + z], "Atomic structure")


def c_config(r):
    z, s, n, _ = r.choice(EL[2:])
    c = _config(z)
    right = ", ".join(map(str, c))
    alts = []
    if len(c) > 1:
        alts.append([c[0], c[1] + 1] + c[2:-1] + ([c[-1] - 1] if len(c) > 2 and c[-1] > 1 else []))
        alts.append(c[:-1] + [c[-1] + 1])
        alts.append(list(reversed(c)))
    alts += [[2, 8, z - 10] if z > 10 else [2, z - 2 + 1], [2, 8, 8, 2], [2, 6], [2, 8, 3]]
    wrong = [", ".join(map(str, w)) for w in alts if sum(w) != z or w != c]
    return fixed(r, f"Electronic configuration of {n} (Z = {z}) is", right, [w for w in wrong if w != right], "Electronic configuration")


def c_valency(r):
    z, s, n, _ = r.choice([e for e in EL if e[0] not in (2, 10, 18)][2:])
    last = _config(z)[-1]
    v = last if last <= 4 else 8 - last
    return q(r, f"Valency of {n} (Z = {z}) is", v, [last, 8 - v if 8 - v != v else v + 1, v + 2], "Valency")


def c_formula(r):
    pairs = [("aluminium", "oxide", "Al₂O₃", ["AlO", "Al₃O₂", "AlO₂"]), ("calcium", "chloride", "CaCl₂", ["CaCl", "Ca₂Cl", "CaCl₃"]),
             ("sodium", "sulphide", "Na₂S", ["NaS", "NaS₂", "Na₂S₂"]), ("magnesium", "nitride", "Mg₃N₂", ["MgN", "Mg₂N₃", "MgN₂"]),
             ("potassium", "oxide", "K₂O", ["KO", "KO₂", "K₂O₂"]), ("aluminium", "chloride", "AlCl₃", ["AlCl", "Al₃Cl", "AlCl₂"])]
    a, b, right, wrong = r.choice(pairs)
    return fixed(r, f"The chemical formula of {a} {b} is", right, wrong, "Writing formulae")


def c_atomicity(r):
    items = [("ozone (O₃)", 3), ("phosphorus (P₄)", 4), ("sulphur (S₈)", 8), ("oxygen (O₂)", 2), ("argon (Ar)", 1)]
    n, a = r.choice(items)
    return q(r, f"Atomicity of {n} is", a, [a + 1, a * 2, a - 1 if a > 1 else 3], "Atomicity")


def c_atoms(r):
    items = [("H₂SO₄", 7), ("CaCO₃", 5), ("C₆H₁₂O₆", 24), ("NH₃", 4), ("Al₂O₃", 5), ("HNO₃", 5), ("CH₄", 5)]
    f, n = r.choice(items)
    return q(r, f"Total number of atoms in one molecule of {f} is", n, [n + 1, n - 1, n * 2], "Molecules")


def c_ph(r):
    v = r.choice([1, 3, 5, 7, 9, 11, 13])
    right = "Neutral" if v == 7 else "Acidic" if v < 7 else "Basic"
    return fixed(r, f"A solution with pH {v} is", right, [x for x in ["Acidic", "Basic", "Neutral", "Cannot say"] if x != right], "pH")


def c_percent(r):
    items = [("H₂O", "hydrogen", Fraction(2, 18)), ("CaCO₃", "calcium", Fraction(40, 100)), ("CO₂", "carbon", Fraction(12, 44)),
             ("NaOH", "sodium", Fraction(23, 40)), ("MgO", "magnesium", Fraction(24, 40))]
    f, e, frac = r.choice(items)
    pct = round(float(frac) * 100, 1)
    return q(r, f"Percentage of {e} by mass in {f} is about", pct, [round(100 - pct, 1), round(pct / 2, 1), round(pct * 1.5, 1)], "Percentage composition", "%")


CONCEPTS = [
    ("Rusting of iron is a", "Chemical change", ["Physical change", "Nuclear change", "No change"], "Changes"),
    ("Melting of ice is a", "Physical change", ["Chemical change", "Combination reaction", "Decomposition"], "Changes"),
    ("Turmeric turns red in", "A base", ["An acid", "Pure water", "Salt solution"], "Indicators"),
    ("Baking soda is", "Sodium hydrogen carbonate", ["Sodium carbonate", "Calcium carbonate", "Sodium chloride"], "Salts"),
    ("CaO + H₂O → Ca(OH)₂ is a", "Combination reaction", ["Decomposition reaction", "Displacement reaction", "Double displacement"], "Types of reactions"),
    ("Fe + CuSO₄ → FeSO₄ + Cu is a", "Displacement reaction", ["Combination reaction", "Decomposition reaction", "Neutralisation"], "Types of reactions"),
    ("The most reactive metal among these is", "Potassium", ["Copper", "Gold", "Silver"], "Metals"),
    ("Which is a noble gas?", "Argon", ["Nitrogen", "Chlorine", "Oxygen"], "Periodic table"),
    ("Isotopes of an element have the same", "Atomic number", ["Mass number", "Number of neutrons", "Atomic mass"], "Isotopes"),
    ("Oxidation means", "Gain of oxygen or loss of hydrogen", ["Gain of hydrogen", "Loss of oxygen", "Gain of electrons"], "Redox"),
]


def c_concept(r):
    t, right, wrong, topic = r.choice(CONCEPTS)
    return fixed(r, t, right, wrong, topic)


CHEMISTRY = {7: [c_symbol, c_ph, c_concept, c_atoms, c_atomicity, c_symbol, c_concept, c_ph, c_molar, c_formula],
             8: [c_symbol, c_molar, c_atomicity, c_valency, c_formula, c_atoms, c_concept, c_ph, c_npe, c_config],
             9: [c_moles, c_particles, c_npe, c_config, c_valency, c_molar, c_atomicity, c_formula, c_concept, c_percent],
             10: [c_ph, c_percent, c_molar, c_moles, c_concept, c_formula, c_config, c_valency, c_particles, c_npe]}


# ─────────────── Mathematics ───────────────
def m_linear(r):
    x, a, b = r.randint(2, 15), r.randint(2, 9), r.randint(1, 30)
    return q(r, f"Solve: {a}x + {b} = {a * x + b}. Then x =", x, [x + 1, x - 1, a * x], "Linear equations")


def m_percent(r):
    p, n = r.choice([5, 10, 12, 15, 20, 25, 40]), r.choice([200, 360, 480, 750, 1200])
    return q(r, f"{p}% of {n} is", Fraction(p * n, 100), [Fraction(p * n, 10), Fraction(n, p), p + n // 100], "Percentage")


def m_si(r):
    P, R, T = r.choice([1000, 2000, 5000, 8000]), r.choice([5, 8, 10, 12]), r.choice([2, 3, 4])
    return q(r, f"Simple interest on Rs. {P} at {R}% per year for {T} years is Rs.", P * R * T // 100, [P * R // 100, P * R * T // 10, P * (R + T) // 100], "Simple interest")


def m_hcf(r):
    g = r.choice([4, 6, 8, 9, 12, 15])
    a, b = g * r.choice([2, 3, 5]), g * r.choice([7, 11, 13])
    return q(r, f"HCF of {a} and {b} is", math.gcd(a, b), [math.gcd(a, b) * 2, a * b // math.gcd(a, b), g // 2 or 1], "HCF and LCM")


def m_lcm(r):
    a, b = r.choice([(4, 6), (8, 12), (9, 15), (12, 18), (10, 25), (14, 21)])
    l = a * b // math.gcd(a, b)
    return q(r, f"LCM of {a} and {b} is", l, [a * b, math.gcd(a, b), l * 2], "HCF and LCM")


def m_square(r):
    n = r.randint(12, 45)
    return q(r, f"√{n * n} is", n, [n + 1, n - 1, n * 2], "Squares and roots")


def m_cube(r):
    n = r.randint(4, 15)
    return q(r, f"∛{n ** 3} is", n, [n + 1, n * n, n - 1], "Cubes")


def m_exp(r):
    a, m, n = r.choice([2, 3, 5]), r.randint(2, 5), r.randint(1, 4)
    return q(r, f"({a}^{m} × {a}^{n}) ÷ {a}^{n} equals", a ** m, [a ** (m + n), a ** (m * n), a * m], "Exponents")


def m_ratio(r):
    a, b, k = r.randint(1, 5), r.randint(2, 7), r.choice([50, 100, 120, 200])
    if a == b:
        b += 1
    return q(r, f"Rs. {k * (a + b)} is divided in the ratio {a} : {b}. The smaller share is Rs.", k * min(a, b), [k * max(a, b), k * (a + b) // 2, k], "Ratio and proportion")


def m_rect(r):
    l, b = r.randint(5, 25), r.randint(3, 15)
    return q(r, f"A rectangle is {l} m long and {b} m wide. Its perimeter is", 2 * (l + b), [l * b, l + b, 4 * (l + b)], "Mensuration", "m")


def m_circle(r):
    rad = r.choice([7, 14, 21, 28, 35])
    return q(r, f"Area of a circle of radius {rad} cm (π = 22/7) is", 22 * rad * rad // 7, [44 * rad // 7, 22 * rad * rad // 14, 22 * rad // 7], "Mensuration", "cm²")


def m_integers(r):
    a, b = r.randint(-20, -2), r.randint(-15, -2)
    return q(r, f"({a}) × ({b}) equals", a * b, [-(a * b), a + b, a - b], "Integers")


def m_fraction(r):
    a, b, c, d = r.randint(1, 5), r.choice([3, 4, 6, 8]), r.randint(1, 5), r.choice([2, 3, 4, 6])
    s = Fraction(a, b) + Fraction(c, d)
    return q(r, f"{a}/{b} + {c}/{d} equals", s, [Fraction(a + c, b + d), Fraction(a * c, b * d), s + 1], "Fractions")


def m_quad(r):
    p, s = r.randint(1, 6), r.randint(1, 7)
    roots = sorted({p, s})
    b, c = -(p + s), p * s
    right = " and ".join(map(str, roots)) if len(roots) == 2 else f"{p} (equal roots)"
    eq = f"x² {'−' if b < 0 else '+'} {abs(b)}x + {c} = 0"
    return fixed(r, f"The roots of {eq} are", right, [f"{-roots[0]} and {-roots[-1]}", f"{roots[0] + 1} and {roots[-1] + 1}", f"{c} and {abs(b)}"], "Quadratic equations")


def m_disc(r):
    a, b, c = r.randint(1, 4), r.randint(3, 9), r.randint(1, 5)
    return q(r, f"The discriminant of {a}x² + {b}x + {c} = 0 is", b * b - 4 * a * c, [b * b + 4 * a * c, b - 4 * a * c, b * b - a * c], "Quadratic equations")


def m_ap(r):
    a, d, n = r.randint(1, 10), r.randint(2, 7), r.randint(8, 25)
    return q(r, f"In the AP {a}, {a + d}, {a + 2 * d}, … the {n}th term is", a + (n - 1) * d, [a + n * d, a * n, a + (n - 2) * d], "Arithmetic progressions")


def m_apsum(r):
    n = r.choice([10, 20, 25, 50, 100])
    return q(r, f"Sum of the first {n} natural numbers is", n * (n + 1) // 2, [n * n, n * (n - 1) // 2, n * (n + 1)], "Arithmetic progressions")


def m_dist(r):
    a, b, k = r.choice([(3, 4), (5, 12), (6, 8), (8, 15)]) + (r.randint(1, 3),)
    x1, y1 = r.randint(-3, 3), r.randint(-3, 3)
    c = int(math.hypot(a, b))
    return q(r, f"Distance between ({x1}, {y1}) and ({x1 + a * k}, {y1 + b * k}) is", c * k, [(a + b) * k, c * k + 1, c], "Coordinate geometry")


def m_trig(r):
    items = [("sin 30°", "1/2"), ("cos 60°", "1/2"), ("tan 45°", "1"), ("sin 90°", "1"), ("cos 0°", "1"), ("tan 60°", "√3"),
             ("sin 60°", "√3/2"), ("cos 30°", "√3/2"), ("sin 0°", "0"), ("tan 30°", "1/√3")]
    t, v = r.choice(items)
    return fixed(r, f"The value of {t} is", v, [x for x in ["0", "1", "1/2", "√3/2", "√3", "1/√3", "2"] if x != v][:3], "Trigonometry")


def m_poly(r):
    a, b, c, x = r.randint(1, 4), r.randint(-6, 6), r.randint(-9, 9), r.randint(-3, 3)
    val = a * x * x + b * x + c
    expr = f"{'' if a == 1 else a}x² {'+' if b >= 0 else '−'} {abs(b)}x {'+' if c >= 0 else '−'} {abs(c)}"
    return q(r, f"If p(x) = {expr}, then p({x}) =", val, [val + a, -val if val else 1, a + b + c if a + b + c != val else val + 2], "Polynomials")


def m_identity(r):
    n = r.choice([98, 99, 101, 102, 103, 997, 1001])
    return q(r, f"Using an identity, {n}² equals", n * n, [n * n + 1, n * n - 1, n * 100], "Algebraic identities")


def m_prob(r):
    items = [("getting an even number on one throw of a die", Fraction(1, 2)), ("getting a number greater than 4 on a die", Fraction(1, 3)),
             ("getting two heads when two coins are tossed", Fraction(1, 4)), ("drawing an ace from a pack of 52 cards", Fraction(1, 13)),
             ("getting a prime number on a die", Fraction(1, 2))]
    t, p = r.choice(items)
    return q(r, f"Probability of {t} is", p, [1 - p if 1 - p != p else Fraction(1, 6), p / 2, Fraction(1, 6) if p != Fraction(1, 6) else Fraction(1, 3)], "Probability")


MATHS = {7: [m_integers, m_fraction, m_linear, m_percent, m_ratio, m_rect, m_exp, m_si, m_hcf, m_lcm],
         8: [m_square, m_cube, m_exp, m_linear, m_percent, m_si, m_identity, m_circle, m_ratio, m_hcf],
         9: [m_poly, m_identity, m_linear, m_dist, m_circle, m_square, m_prob, m_exp, m_percent, m_lcm],
         10: [m_quad, m_disc, m_ap, m_apsum, m_trig, m_dist, m_prob, m_hcf, m_poly, m_circle]}

BANK = {"IITP": PHYSICS, "IITC": CHEMISTRY, "IITM": MATHS}
SUBJECT_NAME = {"IITP": "Physics", "IITC": "Chemistry", "IITM": "Maths"}


def make_test(code: str, cls: int, n: int, per_test: int = 5) -> tuple[str, list]:
    """Test number n (1–10) for this IIT subject and class: questions drawn from that class's topics with fresh numbers."""
    rnd = random.Random(f"{code}-{cls}-{n}")
    pool = BANK[code][cls]
    picks = [pool[(n - 1 + i * 2) % len(pool)] for i in range(per_test)]
    qs, seen = [], set()
    for fn in picks:
        for _ in range(6):
            x = fn(rnd)
            if x[0] not in seen:
                seen.add(x[0]); qs.append(x); break
    topics = list(dict.fromkeys(x[3] for x in qs))
    return f"Class {cls} IIT {SUBJECT_NAME[code]} — Test {n}: {', '.join(topics[:3])}", qs
