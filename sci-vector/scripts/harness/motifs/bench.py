"""Benchtop instruments, a syringe and a two-piece capsule."""

from __future__ import annotations

from ._brush import (
    BLUE,
    CORAL,
    GOLD,
    STEEL,
    TEAL,
    WHITE,
    arc,
    oval,
    shade,
    tint,
    transform,
)


def _metal(p, outline, name, *, dark=False):
    p.shape(outline, p.deep if dark else tint(STEEL, 0.68), name, 1.6)


def light_microscope(p):
    """Side view of a compound microscope with a revolving nosepiece."""
    enamel = tint(STEEL, 0.78)
    p.body(
        "M91 45 L137 45 Q176 46 174 87 L170 166 L126 166 "
        "C145 143 147 91 131 76 Q122 68 93 69Z",
        enamel,
        "Stand",
    )
    p.accent(
        "M151 52 Q172 56 173 82 L169 165 L155 165 Q167 71 151 52Z",
        STEEL,
        0.75,
        "Rear plane",
    )
    p.stroke("M118 62 Q158 62 154 103 L151 137", p.deep, 1.43, "Arm inset")
    p.shine("M116 49 H137 Q164 49 168 70", 2.8)
    p.body(
        "M26 181 L28 169 Q29 163 39 163 H166 Q178 163 180 171 L182 181Z", p.base, "Base"
    )
    _metal(
        p,
        "M26 181 H182 V187 H26Z M35 187 H56 V191 H35Z M148 187 H173 V191 H148Z",
        "Base plate and feet",
        dark=True,
    )
    p.shine("M35 167 H106 M114 167 H120", 2.2)
    _metal(p, "M59 163 L64 152 H104 L109 163Z", "Illuminator")
    p.shape(oval(84, 152, 20, 3.9), tint(TEAL, 0.52), "Collector lens", 1.35)
    _metal(p, "M62 124 H106 L99 136 H69Z M72 136 H96 V142 H72Z", "Condenser")
    _metal(p, "M30 114 H152 V124 H30Z", "Stage", dark=True)
    p.shape("M46 110 H112 V114 H46Z", tint(TEAL, 0.75), "Slide", 1.2)
    p.stroke("M106 108 H121 L126 113", STEEL, 3.1, "Slide clip")
    for angle, length, band in ((38, 22, CORAL), (-38, 25, GOLD), (0, 32, BLUE)):

        def lens(d, angle=angle):
            return transform(d, 84 - angle / 4, 72, angle)

        _metal(
            p,
            lens(f"M-8 0 H8 V{length - 6} L5 {length} H-5 L-8 {length - 6}Z"),
            "Objective",
        )
        p.shape(lens(f"M-8 {length - 11} H8 v4 H-8Z"), band, "Magnification band", 1)
        if p.detail >= 2:
            p.shine(lens(f"M-4 7 V{length - 5}"), 1.6)
            p.stroke(lens(f"M-5 {length} H5"), p.ink, 2.3, "Lens rim")
    p.body("M68 66 V49 L92 36 Q111 32 116 44 L114 59 L105 68Z", p.base, "Head")
    _metal(
        p,
        "M58 63 Q82 67 110 62 L113 71 Q90 78 56 72Z",
        "Revolving nosepiece",
        dark=True,
    )
    for x, y in ((74, 43), (64, 49)):

        def tube(d, x=x, y=y):
            return transform(d, x, y, -49)

        _metal(p, tube("M-9 -28 H9 V10 H-9Z"), "Eyepiece tube")
        _metal(
            p,
            tube("M-7 -40 H7 V-28 H-7Z M-10 -44 H10 V-39 H-10Z"),
            "Eyepiece",
            dark=True,
        )
        p.shine(tube("M-5 -26 V1"), 2)
        if p.detail == 3:
            p.stroke(tube("M-8 -24 H8 M-8 -21 H8"), p.deep, 0.9, "Diopter ring")
    for r, c, name in (
        (17, p.deep, "Coarse focus"),
        (12, p.base, "Focus dial"),
        (7, enamel, "Fine focus"),
    ):
        p.shape(oval(148, 134, r, r), c, name, 1.55)
        p.shine(arc(148, 134, r - 2, r - 2, 194, 262), 1.35)
    if p.detail >= 2:
        p.stroke(
            "M34 118 H112 M66 130 H102 M118 59 Q142 58 151 70",
            STEEL,
            1.1,
            "Machined edge",
        )
        p.bead(157, 172, 3.9, GOLD, "Illuminator control")
    if p.detail == 3:
        for x in range(61, 109, 4):
            p.stroke([(x, 66), (x + 1, 70)], WHITE, 0.8, "Nosepiece knurling", 0.6)
        p.hatch(
            [(164, 154), (165, 137), (167, 115), (168, 98)],
            [(157, 154), (159, 137), (161, 115), (164, 98)],
            19,
            opacity=0.37,
        )


def sequencer(p):
    """Benchtop sequencer with the flow cell drawer extended."""
    enamel = tint(STEEL, 0.81)
    _metal(p, "M26 154 H167 L185 136 V145 L166 163 H26Z", "Plinth", dark=True)
    p.body(
        "M17 54 Q17 47 25 41 L48 23 Q51 21 56 21 H176 Q188 21 188 34 V133 "
        "Q188 139 181 144 L163 156 H25 Q17 156 17 148Z",
        enamel,
        "Instrument enclosure",
    )
    p.shape(
        "M154 49 L185 26 Q188 29 188 38 V133 Q188 139 181 144 L160 156 V56Z",
        tint(STEEL, 0.36),
        "Side panel",
        1.42,
    )
    p.body(
        "M17 59 Q17 45 30 45 H148 Q161 45 161 57 V144 Q161 156 150 156 H28 "
        "Q17 156 17 145Z",
        enamel,
        "Front panel",
        1.8,
    )
    p.shape("M17 62 Q17 45 30 45 H148 Q161 45 161 57 V106 H17Z", p.base, "Optics cover")
    p.accent("M20 81 H160 V105 H18Z", p.deep, 0.37, "Cover shade")
    p.shine("M25 56 Q26 50 33 50 H140 M32 40 L49 26 H166", 2.35)
    p.shape(
        "M29 58 H102 Q105 58 105 61 V95 H26 V61 Q26 58 29 58Z",
        p.deep,
        "Display bezel",
        1.4,
    )
    p.shape("M31 63 H100 V90 H31Z", tint(TEAL, 0.83), "Display", 1.2)
    if p.detail >= 2:
        # Pictogram of a cartridge, without invented readings or instrument text.
        p.shape(
            "M53 68 H74 L78 72 V85 H53Z", tint(STEEL, 0.66), "Cartridge pictogram", 1.1
        )
        p.stroke(
            "M58 72 V81 M63 72 V81 M68 72 V81 M73 74 V81", TEAL, 1.65, "Flow lanes"
        )
        p.bead(145, 63, 4.6, TEAL, "Power switch", 1.2)
    _metal(p, "M26 113 H104 V139 H26Z", "Drawer aperture", dark=True)
    _metal(p, "M112 109 H154 V148 H112Z", "Reagent compartment")
    p.stroke("M122 118 H143", p.deep, 3.8, "Recessed pull")
    p.shape("M31 121 H100 L83 158 H10Z", tint(STEEL, 0.42), "Drawer rails", 1.75)
    p.shape("M39 125 H91 L78 151 H24Z", tint(TEAL, 0.68), "Flow cell", 1.45)
    for x in range(40, 87, 6):
        p.stroke([(x + 1, 128), (x - 9, 147)], p.deep, 1.25, "Flow cell lane")
    p.body(
        "M10 154 H85 V171 Q85 175 80 175 H15 Q10 175 10 171Z",
        p.base,
        "Drawer front",
        1.8,
    )
    p.shine("M16 158 H78", 2.2)
    if p.detail == 3:
        p.accent(
            "M40 64 H49 L40 89 H32Z M53 64 H57 L48 89 H44Z",
            WHITE,
            0.69,
            "Display reflection",
        )
        p.stroke("M29 99 H99 M115 114 H150 M86 144 H101", p.deep, 1.0, "Panel lip")
        for y in range(99, 132, 4):
            p.stroke([(166, y), (183, y - 13)], p.deep, 1.24, "Cooling vent", 0.74)
        p.stroke(
            "M165 100 L186 84 M167 58 L183 45 M114 143 H150", p.deep, 0.94, "Panel seam"
        )


def flow_cytometer(p):
    """Cutaway showing a sample tube, sheath flow, laser and collection optics."""
    enamel = tint(STEEL, 0.78)
    _metal(p, "M20 167 H181 V177 H20Z", "Base", dark=True)
    p.body(
        "M13 40 Q13 25 28 25 H166 Q184 25 184 45 V167 Q184 172 178 172 H20 "
        "Q13 172 13 164 V156 H67 V115 H13Z",
        enamel,
        "Housing",
    )
    p.shape("M14 52 V39 Q14 26 29 26 H167 Q183 26 183 43 V52Z", p.base, "Optics hood")
    p.shine("M20 40 Q20 31 32 31 H150", 2.45)
    p.shape("M14 155 H71 V167 H14Z", p.deep, "Tube support")
    p.body(
        "M28 114 H50 V141 C50 158 28 158 28 141Z", tint(TEAL, 0.85), "Sample tube", 1.6
    )
    p.shape("M31 133 H47 V141 C47 154 31 154 31 141Z", tint(CORAL, 0.41), "Sample", 1.1)
    p.tube(
        "M39 138 V89 Q39 66 59 66 H93 Q104 66 104 77 V92",
        STEEL,
        3.5,
        "Sample line",
        1.1,
    )
    _metal(p, "M22 112 H56 V118 H22Z M30 118 H48 V124 H30Z", "Sample inlet", dark=True)
    p.shine("M33 126 V143", 1.6)
    p.shape("M82 61 H173 V151 H82Z", p.deep, "Optical bench")
    p.shape(
        "M92 66 H116 V86 L109 101 V123 L115 142 H93 L99 123 V101 L92 86Z",
        tint(TEAL, 0.71),
        "Flow cell",
        1.4,
    )
    p.tube("M82 66 H98 Q104 66 104 72", STEEL, 3.5, "Intake", 1.0)
    p.stroke("M104 72 V140", TEAL, 2.6, "Focused stream")
    p.stroke("M73 111 H164", tint(BLUE, 0.27), 2.35, "Excitation beam")
    _metal(p, "M52 103 H74 V115 H52Z", "Laser")
    p.shape("M73 106 H79 V114 H73Z", BLUE, "Laser aperture", 1.15)
    for y in (74, 92, 111, 128, 138):
        p.bead(104, y, 3.2, CORAL if y != 111 else GOLD, "Cell", 0.87)
    p.shape(oval(126, 111, 3.2, 12), tint(TEAL, 0.59), "Collection lens", 1.4)
    p.stroke(
        "M105 110 L126 103 L141 111 L126 119Z M141 111 V85",
        GOLD,
        1.4,
        "Collected light",
    )
    p.tube("M135 105 L147 117", tint(STEEL, 0.55), 2.4, "Dichroic mirror", 0.96)
    for x, y, a in ((155, 111, 0), (141, 83, -90)):
        _metal(p, transform("M0 -9 H14 V9 H0Z", x, y, a), "Detector")
        p.shape(transform("M-3 -6 H0 V6 H-3Z", x, y, a), GOLD, "Filter", 0.85)
    if p.detail >= 2:
        p.bead(167, 39, 4.6, TEAL, "Power switch")
        p.stroke(
            "M80 60 V152 H174 M23 83 H31 M23 88 H30 M23 93 H30",
            STEEL,
            1.24,
            "Enclosure seams",
        )
        p.shine("M25 160 H64 M95 68 V84", 1.55)
    if p.detail == 3:
        for x in range(116, 169, 4):
            p.stroke([(x, 157), (x - 2, 165)], p.deep, 0.87, "Vent")
        p.dots(
            [(35, 136, 1), (41, 143, 1.2), (44, 138, 1.1), (36, 145, 1.1)],
            CORAL,
            "Suspended cells",
        )


def syringe(p):
    """Graduated barrel, stopper, plunger and bevelled needle."""

    def local(d):
        return transform(d, 100, 100, -44)

    _metal(p, local("M-119 1.2 L-113 -1.2 H-52 V1.2Z"), "Needle")
    p.shape(local("M-65 -4 H-55 V-7 H-39 V7 H-55 V4 H-65Z"), p.base, "Needle hub", 1.6)
    _metal(p, local("M26 -7 H102 V7 H26Z"), "Plunger rod")
    p.stroke(local("M64 1 H101"), STEEL, 2.2, "Plunger rib")
    p.body(
        local("M-45 -8 H-39 L-34 -16 H60 V16 H-34 L-39 8 H-45Z"),
        tint(p.base, 0.84),
        "Barrel",
    )
    p.shape(local("M-37 -6 L-32 -13 H22 V13 H-32 L-37 6Z"), p.light, "Liquid", 1.15)
    p.accent(local("M-35 7 H58 V14 H-33Z"), p.deep, 0.38, "Barrel shade")
    _metal(p, local("M19 -13 H31 V13 H19 L16 0Z"), "Rubber stopper", dark=True)
    p.shape(
        local("M57 -26 Q60 -29 63 -26 V26 Q60 29 57 26Z"),
        tint(STEEL, 0.61),
        "Finger flange",
        1.62,
    )
    p.body(local("M100 -18 Q104 -21 107 -18 V18 Q104 21 100 18Z"), p.base, "Thumb rest")
    p.shine(local("M-31 -10 H13 M34 -10 H53 M-61 -2 H-44"), 2.8)
    for i in range(16 if p.detail >= 2 else 6):
        x = -28 + (5 if p.detail >= 2 else 15) * i
        h = 3 if p.detail == 1 or i % 3 == 0 else 8
        p.stroke(local(f"M{x} {h} V13"), p.ink, 1.3, "Graduation")
    if p.detail == 3:
        p.stroke(
            local("M22 -12 V12 M27 -12 V12 M-53 -4 H-45 M-53 4 H-45"),
            STEEL,
            1.25,
            "Seal ribs",
        )
        p.stroke(local("M-111 0 H-67"), p.ink, 0.63, "Needle lumen")
        p.shine(local("M59 -23 V22 M102 -16 V15"), 1.5)


def capsule(p):
    """Overlapping cap and translucent body, with granules visible inside."""

    def local(d):
        return transform(d, 100, 100, -39)

    p.body(
        local("M-52 -34 H16 V34 H-52 C-97 34 -97 -34 -52 -34Z"),
        tint(GOLD, 0.8),
        "Capsule body",
    )
    for j in range(4):
        for i in range(5):
            x, y = -66 + i * 14 + 6 * (j % 2), -21 + j * 14
            x += p.rng.uniform(-1.6, 1.6)
            y += p.rng.uniform(-1, 1)
            u, v = local([("M", (x, y))])[0][1]
            p.bead(
                u, v, 5.2, GOLD if (i + j) % 3 else tint(CORAL, 0.39), "Granule", 0.94
            )
    p.accent(
        local("M-85 0 Q-76 24 -52 21 H5 V33 H-52 Q-84 32 -85 0Z"),
        shade(GOLD),
        0.37,
        "Body shade",
    )
    p.body(
        local("M-5 -36 H52 C72 -36 88 -20 88 0 C88 20 72 36 52 36 H-5 Q-13 0 -5 -36Z"),
        p.base,
        "Cap",
    )
    p.accent(
        local("M-8 18 H54 Q84 16 87 -6 Q89 34 52 35 H-5Z"), p.deep, 0.54, "Cap shade"
    )
    p.shine(
        local("M-75 -17 Q-66 -28 -53 -28 H-20 M2 -28 H43 M50 -28 Q69 -29 77 -15"), 4.2
    )
    if p.detail >= 2:
        p.stroke(local("M-1 -34 Q-9 0 -1 34"), p.deep, 1.62, "Locking ring")
        p.shine(local("M3 -29 Q-2 -8 1 14"), 1.8)
    if p.detail == 3:
        p.stroke(
            local("M-64 28 Q-59 31 -43 31 H-12 M-2 31 H53 Q69 31 78 18"),
            p.ink,
            0.95,
            "Shell contour",
            0.54,
        )
