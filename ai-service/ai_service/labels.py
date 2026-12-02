"""Catégories de déchets, dangerosité et mots-clés (FR / AR translittéré / EN)."""

# code -> (libellé FR, dangerosité 0..1)
CATEGORIES = {
    "plastique":     ("Plastique (bouteilles, emballages)", 0.20),
    "papier_carton": ("Papier / carton", 0.10),
    "verre":         ("Verre", 0.30),
    "metal":         ("Métal / canettes", 0.30),
    "organique":     ("Déchets organiques", 0.25),
    "textile":       ("Textile", 0.15),
    "dangereux":     ("Déchets dangereux (piles, huiles, produits chimiques)", 0.95),
    "electronique":  ("Déchets électroniques (DEEE)", 0.70),
    "encombrants":   ("Encombrants (meubles, matelas)", 0.50),
    "gravats":       ("Gravats / déchets de chantier", 0.55),
    "tout_venant":   ("Tout-venant / non recyclable", 0.30),
}
CATEGORY_CODES = list(CATEGORIES.keys())

KEYWORDS = {
    "plastique": ["plastique", "bouteille", "bidon", "sachet", "emballage", "plastic", "bottle", "bag", "قارورة", "kis", "qarroura"],
    "papier_carton": ["papier", "carton", "journal", "magazine", "paper", "cardboard", "ورق", "waraq"],
    "verre": ["verre", "bocal", "glass", "jar", "زجاج", "zejej"],
    "metal": ["metal", "métal", "canette", "boite de conserve", "conserve", "can", "aluminium", "حديد"],
    "organique": ["organique", "nourriture", "épluchure", "fruit", "legume", "légume", "food", "compost", "restes", "أكل"],
    "textile": ["textile", "vetement", "vêtement", "chaussure", "tissu", "clothes", "ملابس"],
    "dangereux": ["pile", "batterie", "huile", "peinture", "solvant", "chimique", "toxique", "medicament", "médicament",
                  "seringue", "amiante", "battery", "oil", "paint", "toxic"],
    "electronique": ["electronique", "électronique", "ordinateur", "telephone", "téléphone", "tv", "télé", "frigo",
                     "cable", "câble", "chargeur", "appareil", "laptop", "phone"],
    "encombrants": ["meuble", "matelas", "canape", "canapé", "armoire", "sommier", "encombrant", "sofa", "mattress", "table"],
    "gravats": ["gravat", "gravats", "chantier", "béton", "beton", "brique", "parpaing", "carrelage", "sable", "rubble"],
    "tout_venant": ["tout-venant", "ordures", "sac poubelle", "divers", "mélange", "melange", "trash"],
}

# Indices de dépôt sauvage / gravité
DUMPING_WORDS = ["dépôt", "depot", "décharge", "decharge", "anarchique", "sauvage", "tas", "amas", "accumulation",
                 "montagne", "illégal", "illegal", "dump", "pile de"]
SEVERITY_WORDS = ["brûlé", "brule", "brûle", "feu", "fumée", "odeur", "rats", "danger", "toxique", "bloque",
                  "route", "école", "ecole", "rivière", "oued", "débordement", "deborde", "énorme", "enorme", "gros"]
