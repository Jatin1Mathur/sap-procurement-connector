"""Material groups and example texts for the invented data.

Every material has a clean SAP text first, then texts as buyers type them by hand:
short forms, German words, missing details.
"""

MATERIAL_GROUPS = {
    "COPPER": "Copper and conductors",
    "INSULAT": "Insulation material",
    "CASTING": "Steel and castings",
    "ELECTRON": "Electronics and sensors",
    "FASTENER": "Fasteners and seals",
    "OILGAS": "Oil and gas filling",
    "PACKAGE": "Packaging and transport",
}

# material group -> list of (material number, usual price in EUR, price unit, texts)
CATALOG = {
    "COPPER": [
        ("CU-1001", 48.0, 1, ["Copper winding wire 2.5 mm", "winding wire copper 2,5", "Kupferdraht 2.5mm Wicklung"]),
        ("CU-1002", 310.0, 1, ["Copper busbar 60x10 mm", "busbar Cu 60x10", "Stromschiene Kupfer 60x10"]),
        ("CU-1003", 22.5, 1, ["Flexible copper braid 50 mm2", "Cu braid flexible 50", "Kupferlitze flexibel"]),
        ("CU-1004", 95.0, 1, ["Aluminium conductor strip 1 mm", "alu conductor strip", "Aluband Leiter 1mm"]),
    ],
    "INSULAT": [
        ("IN-2001", 14.0, 1, ["Insulation paper 0.08 mm roll", "insul. paper roll 0,08", "Isolierpapier Rolle"]),
        ("IN-2002", 1250.0, 1, ["Porcelain insulator 145 kV", "insulator porcelain 145kV", "Porzellanisolator 145 kV"]),
        ("IN-2003", 1980.0, 1, ["Composite insulator 245 kV", "comp. insulator silicone 245", "Verbundisolator 245 kV"]),
        ("IN-2004", 36.0, 1, ["Epoxy resin casting compound", "epoxy resin compound", "Epoxidharz Giessharz"]),
    ],
    "CASTING": [
        ("ST-3001", 860.0, 1, ["Steel tank housing welded", "welded housing steel", "Stahlgehaeuse geschweisst"]),
        ("ST-3002", 145.0, 1, ["Aluminium flange casting DN200", "flange alu cast DN 200", "Flansch Aluguss DN200"]),
        ("ST-3003", 74.0, 1, ["Steel mounting bracket galvanised", "bracket galv. steel", "Halterung Stahl verzinkt"]),
        ("ST-3004", 415.0, 1, ["Silicon steel core lamination", "core sheet electrical steel", "Kernblech Elektroband"]),
    ],
    "ELECTRON": [
        ("EL-4001", 132.0, 1, ["Temperature sensor PT100", "temp sensor pt 100", "Temperaturfuehler PT100"]),
        ("EL-4002", 268.0, 1, ["Gas density monitor with contact", "density monitor SF6 contact", "Dichtewaechter mit Kontakt"]),
        ("EL-4003", 57.0, 1, ["Terminal block 24 pole", "terminal blk 24p", "Klemmleiste 24-polig"]),
        ("EL-4004", 340.0, 1, ["Partial discharge measuring module", "PD measuring module", "TE Messmodul"]),
    ],
    # Small parts are priced per 100 pieces: the SAP price unit is 100, not 1
    "FASTENER": [
        ("FA-5001", 18.0, 100, ["Hexagon bolt M12x40 A4", "hex bolts M12 x 40", "Sechskantschraube M12x40"]),
        ("FA-5002", 6.5, 100, ["Washer M12 stainless", "washers m12 inox", "Unterlegscheibe M12"]),
        ("FA-5003", 210.0, 100, ["O-ring EPDM 120x5", "o ring 120 x 5 epdm", "Dichtring EPDM 120x5"]),
        ("FA-5004", 34.0, 100, ["Hexagon nut M12 A4", "hex nuts M12", "Sechskantmutter M12"]),
    ],
    "OILGAS": [
        ("OG-6001", 2.9, 1, ["Transformer oil mineral drum", "mineral oil transformer", "Transformatorenoel Fass"]),
        ("OG-6002", 21.0, 1, ["SF6 gas cylinder 40 kg", "sf6 gas bottle", "SF6 Gasflasche 40kg"]),
        ("OG-6003", 4.8, 1, ["Synthetic ester insulating fluid", "ester fluid synthetic", "Esterfluessigkeit"]),
        ("OG-6004", 1.6, 1, ["Nitrogen gas cylinder", "N2 gas cylinder", "Stickstoff Gasflasche"]),
    ],
    "PACKAGE": [
        ("PK-7001", 185.0, 1, ["Wooden transport crate 2 m", "wood crate transport", "Holzkiste Transport 2m"]),
        ("PK-7002", 11.0, 1, ["Euro pallet heat treated", "pallets euro HT", "Europalette"]),
        ("PK-7003", 3.2, 1, ["Desiccant bag transport 500 g", "desiccant bags", "Trockenmittelbeutel"]),
        ("PK-7004", 64.0, 1, ["Shock indicator for crates", "shock label crate", "Schockindikator Kiste"]),
    ],
}
