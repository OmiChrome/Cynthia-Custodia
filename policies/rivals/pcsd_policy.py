"""Active submission policy: policy10 logic, promoted after boss-mode evidence.

This is policy10 unchanged except for this status header. It adds policy9's
exact opponent-speed lookup to policy8's guarded Espeon/Garchomp switches.
Promotion followed 500 seeds x 28 boss-mode variants (65.69% vs policy4 63.95%)
and a 200-seed holdout (64.89% vs 62.98%), with no regressions on public,
Glaceon, Salamence, or troll rows. Self-contained: no imports, no file/network
access, and no hidden-state assumptions. Uses only the public observation.
"""
OPP_STATS = {
    "abomasnow":(165,112,95,112,105,80), "absol":(140,150,80,95,80,95), "aerodactyl":(155,125,85,80,95,150), "aggron":(145,130,200,80,80,70),
    "alakazam":(130,70,65,155,105,140), "altaria":(150,90,110,90,125,100), "ambipom":(150,120,86,80,86,135), "ampharos":(165,95,95,135,110,75),
    "arbok":(135,105,89,85,99,100), "arcanine":(165,130,100,120,100,115), "arceus":(195,140,140,140,140,140), "armaldo":(150,145,120,90,100,65),
    "articuno":(165,105,120,115,145,105), "azelf":(150,145,90,145,90,135), "banette":(139,135,85,103,83,85), "bastiodon":(135,72,188,67,158,50),
    "bellossom":(150,100,105,110,120,70), "blastoise":(154,103,120,105,125,98), "blaziken":(155,140,90,130,90,100), "blissey":(330,30,30,95,155,75),
    "breloom":(135,150,100,80,80,90), "bronzong":(142,109,136,99,136,53), "cacturne":(145,135,80,135,80,75), "camerupt":(145,120,90,125,95,60),
    "carnivine":(149,120,92,110,92,66), "celebi":(175,120,120,120,120,120), "chansey":(325,25,25,55,125,70), "charizard":(153,104,98,129,105,120),
    "cherrim":(145,80,90,107,98,105), "claydol":(135,90,125,90,140,95), "clefable":(170,90,93,105,110,80), "cloyster":(125,115,200,105,65,90),
    "cradily":(161,101,117,101,127,63), "crawdaunt":(138,140,105,110,75,75), "cresselia":(195,90,140,95,150,105), "crobat":(160,110,100,90,100,150),
    "darkrai":(145,110,110,155,110,145), "deoxys-normal":(125,170,70,170,70,170), "dewgong":(165,90,100,90,115,90), "dialga":(175,140,140,170,120,110),
    "dodrio":(135,130,90,80,80,120), "donphan":(165,140,140,80,80,70), "dragonite":(166,154,115,120,120,100), "drapion":(145,110,130,80,95,115),
    "drifblim":(225,100,64,110,74,100), "dusclops":(115,90,150,80,150,45), "dusknoir":(120,120,155,85,155,65), "electabuzz":(140,103,77,115,105,125),
    "electivire":(150,143,87,115,105,115), "electrode":(135,70,90,100,100,160), "empoleon":(159,106,108,131,121,80), "entei":(190,135,105,110,95,120),
    "espeon":(140,85,80,150,115,130), "exeggutor":(170,115,105,145,85,75), "exploud":(179,111,83,111,83,88), "fearow":(140,110,85,81,81,120),
    "feraligatr":(160,125,120,99,103,98), "flareon":(140,150,80,115,130,85), "floatzel":(160,125,75,105,70,135), "flygon":(155,120,100,100,100,120),
    "forretress":(150,110,160,80,80,60), "froslass":(145,100,90,100,90,130), "gallade":(143,145,85,85,135,100), "garchomp":(183,150,115,100,105,122),
    "gardevoir":(143,85,85,145,135,100), "gastrodon":(186,103,88,112,102,59), "gengar":(135,85,80,150,95,130), "girafarig":(145,100,85,110,85,105),
    "giratina-altered":(225,120,140,120,140,110), "glaceon":(140,80,130,150,115,85), "glalie":(155,100,100,100,100,100), "gligar":(140,95,125,55,85,105),
    "gliscor":(150,115,145,65,95,115), "golbat":(150,100,90,85,95,110), "golduck":(155,102,98,115,100,105), "golem":(155,130,150,75,85,65),
    "gorebyss":(130,104,125,134,95,72), "granbull":(165,140,95,80,80,65), "groudon":(175,170,160,120,110,110), "grumpig":(155,65,85,110,130,100),
    "gyarados":(170,145,99,80,120,101), "hariyama":(219,140,80,60,80,70), "heatran":(166,110,126,150,126,97), "heracross":(155,145,95,60,115,105),
    "hippowdon":(183,132,138,88,92,67), "hitmonchan":(125,125,99,55,130,96), "hitmonlee":(125,140,73,55,130,107), "hitmontop":(125,115,115,55,130,90),
    "ho-oh":(181,150,110,130,174,110), "honchkrow":(175,145,72,125,72,91), "houndoom":(150,110,70,130,100,115), "huntail":(130,124,125,114,95,72),
    "hypno":(160,93,90,93,135,87), "infernape":(151,124,91,124,91,128), "jirachi":(175,120,120,120,120,120), "jolteon":(140,85,80,130,115,150),
    "jumpluff":(150,75,90,75,105,130), "jynx":(140,70,55,135,115,115), "kabutops":(135,135,125,85,90,100), "kangaskhan":(180,115,100,60,100,110),
    "kecleon":(135,110,90,80,140,60), "kingdra":(150,115,115,115,115,105), "kingler":(130,150,135,70,70,95), "kyogre":(175,120,110,170,160,110),
    "lairon":(135,110,160,70,70,60), "lanturn":(200,78,78,96,96,87), "lapras":(205,105,100,105,115,80), "latias":(155,100,110,130,150,130),
    "latios":(155,110,100,150,130,130), "leafeon":(140,130,150,80,85,115), "lickilicky":(185,105,115,100,115,70), "lopunny":(140,96,104,74,116,125),
    "lucario":(145,130,90,135,90,110), "ludicolo":(155,90,90,110,120,90), "lugia":(181,110,150,110,174,130), "lumineon":(144,89,96,89,106,111),
    "lunatone":(145,75,85,115,105,90), "luxray":(155,140,99,115,99,90), "machamp":(165,150,100,85,105,75), "magmar":(140,115,77,120,105,113),
    "magmortar":(150,115,87,145,115,103), "magneton":(125,80,115,140,90,90), "magnezone":(145,90,135,150,110,80), "mamoswine":(185,150,100,90,80,100),
    "manaphy":(175,120,120,120,120,120), "manectric":(145,95,80,125,80,125), "mantine":(140,60,90,100,160,90), "meganium":(155,102,120,103,120,100),
    "mesprit":(155,125,125,125,125,100), "metagross":(155,155,150,115,110,90), "mew":(175,120,120,120,120,120), "mewtwo":(181,130,110,174,110,150),
    "milotic":(170,80,99,120,145,101), "miltank":(170,100,125,60,90,120), "misdreavus":(135,80,80,105,105,105), "mismagius":(135,80,80,125,125,125),
    "moltres":(165,120,110,145,105,110), "mr-mime":(115,65,85,120,140,110), "muk":(180,125,95,85,120,70), "nidoking":(156,112,97,105,95,105),
    "nidoqueen":(165,102,107,95,105,96), "ninetales":(148,96,95,101,120,120), "ninjask":(136,110,65,70,70,180), "noctowl":(175,70,70,96,116,90),
    "octillery":(150,125,95,125,95,65), "omastar":(145,80,145,135,90,75), "palkia":(165,140,120,170,140,120), "pelipper":(135,70,120,105,90,85),
    "persian":(140,90,80,85,85,135), "phione":(155,100,100,100,100,100), "pidgeot":(158,100,95,90,90,111), "piloswine":(175,120,100,80,80,70),
    "pinsir":(140,145,120,75,90,105), "politoed":(165,95,95,110,120,90), "poliwrath":(165,105,115,90,110,90), "porygon-z":(160,100,90,155,95,110),
    "porygon2":(160,100,110,125,115,80), "primeape":(140,125,80,80,90,115), "probopass":(135,75,165,95,170,60), "purugly":(146,102,84,84,79,132),
    "quagsire":(170,105,105,85,85,55), "qwilfish":(140,115,95,75,75,105), "raichu":(135,110,75,110,100,120), "raikou":(165,105,95,135,120,135),
    "rampardos":(172,185,80,85,70,78), "rapidash":(140,120,90,100,100,125), "rayquaza":(180,170,110,170,110,115), "regice":(155,70,120,120,220,70),
    "regigigas":(185,180,130,100,130,120), "regirock":(155,120,220,70,120,70), "registeel":(155,95,170,95,170,70), "relicanth":(175,110,150,65,85,75),
    "rhydon":(180,150,140,65,65,60), "rhyperior":(190,160,150,75,75,60), "roserade":(135,90,75,145,125,110), "rotom":(125,70,97,115,97,111),
    "salamence":(170,155,100,130,100,120), "sandslash":(150,120,130,65,75,85), "sceptile":(145,105,85,125,105,140), "scizor":(145,150,120,75,100,85),
    "scyther":(145,130,100,75,100,125), "seadra":(130,85,115,115,65,105), "seaking":(155,112,85,85,100,88), "seviper":(148,120,80,120,80,85),
    "sharpedo":(145,140,60,115,60,115), "shaymin-land":(175,120,120,120,120,120), "shiftry":(165,120,80,110,80,100), "shuckle":(95,30,250,30,250,25),
    "skarmory":(140,100,160,60,90,90), "skuntank":(178,113,87,91,81,104), "slaking":(225,180,120,115,85,120), "slowbro":(170,95,130,120,100,50),
    "slowking":(170,95,100,120,130,50), "sneasel":(130,115,75,55,95,135), "snorlax":(235,130,85,85,130,50), "solrock":(145,115,105,75,85,90),
    "spiritomb":(125,112,128,112,128,55), "stantler":(148,115,82,105,85,105), "staraptor":(160,140,90,70,70,120), "starmie":(135,95,105,120,105,135),
    "steelix":(150,105,220,75,85,50), "suicune":(175,95,135,110,135,105), "swalot":(175,93,103,93,103,75), "swampert":(175,130,110,105,110,80),
    "swellow":(135,105,80,70,70,145), "tangela":(140,75,135,120,60,80), "tangrowth":(175,120,145,130,70,70), "tauros":(150,120,115,60,90,130),
    "tentacruel":(155,90,85,100,140,120), "togekiss":(160,70,115,140,135,100), "torkoal":(145,105,160,105,90,40), "torterra":(170,129,125,95,105,76),
    "toxicroak":(158,126,85,106,85,105), "tropius":(174,88,103,92,107,71), "typhlosion":(153,104,98,129,105,120), "tyranitar":(175,154,130,115,120,81),
    "umbreon":(170,85,130,80,150,85), "ursaring":(165,150,95,95,95,75), "uxie":(150,95,150,95,150,115), "vaporeon":(205,85,80,130,115,85),
    "venomoth":(145,85,80,110,95,110), "venusaur":(155,102,103,120,120,100), "vespiquen":(145,100,122,100,122,60), "victreebel":(155,125,85,120,80,90),
    "vigoroth":(155,100,100,75,75,110), "vileplume":(150,100,105,120,110,70), "wailord":(245,110,65,110,65,80), "walrein":(185,100,110,115,110,85),
    "weavile":(145,140,85,65,105,145), "weezing":(140,110,140,105,90,80), "whiscash":(185,98,93,96,91,80), "xatu":(140,95,90,115,90,115),
    "yanmega":(161,96,106,136,76,115), "zangoose":(148,135,80,80,80,110), "zapdos":(165,110,105,145,110,120),
}

MOVE_INFO = {
    "absorb":("grass","special",20,100,0,0), "acid":("poison","special",40,100,0,0), "aerial-ace":("flying","physical",60,100,0,0),
    "aeroblast":("flying","special",100,95,0,1), "air-cutter":("flying","special",55,95,0,1), "air-slash":("flying","special",75,95,0,0),
    "ancient-power":("rock","special",60,100,0,0), "aqua-jet":("water","physical",40,100,1,0), "aqua-tail":("water","physical",90,90,0,0),
    "arm-thrust":("fighting","physical",15,100,0,0), "astonish":("ghost","physical",30,100,0,0), "attack-order":("bug","physical",90,100,0,1),
    "aura-sphere":("fighting","special",90,100,0,0), "aurora-beam":("ice","special",65,100,0,0), "barrage":("normal","physical",15,85,0,0),
    "bite":("dark","physical",60,100,0,0), "blaze-kick":("fire","physical",85,90,0,1), "blizzard":("ice","special",120,70,0,0),
    "body-slam":("normal","physical",85,100,0,0), "bone-club":("ground","physical",65,85,0,0), "bone-rush":("ground","physical",25,80,0,0),
    "bonemerang":("ground","physical",50,90,0,0), "brave-bird":("flying","physical",120,100,0,0), "brick-break":("fighting","physical",75,100,0,0),
    "bubble":("water","special",20,100,0,0), "bubble-beam":("water","special",65,100,0,0), "bug-bite":("bug","physical",60,100,0,0),
    "bug-buzz":("bug","special",90,100,0,0), "bullet-punch":("steel","physical",40,100,1,0), "bullet-seed":("grass","physical",10,100,0,0),
    "charge-beam":("electric","special",50,90,0,0), "chatter":("flying","special",60,100,0,0), "comet-punch":("normal","physical",18,85,0,0),
    "confusion":("psychic","special",50,100,0,0), "constrict":("normal","physical",10,100,0,0), "crabhammer":("water","physical",90,85,0,1),
    "cross-chop":("fighting","physical",100,80,0,1), "cross-poison":("poison","physical",70,100,0,1), "crunch":("dark","physical",80,100,0,0),
    "crush-claw":("normal","physical",75,95,0,0), "cut":("normal","physical",50,95,0,0), "dark-pulse":("dark","special",80,100,0,0),
    "discharge":("electric","special",80,100,0,0), "dizzy-punch":("normal","physical",70,100,0,0), "double-edge":("normal","physical",120,100,0,0),
    "double-hit":("normal","physical",35,90,0,0), "double-kick":("fighting","physical",30,100,0,0), "double-slap":("normal","physical",15,85,0,0),
    "dragon-breath":("dragon","special",60,100,0,0), "dragon-claw":("dragon","physical",80,100,0,0), "dragon-pulse":("dragon","special",90,100,0,0),
    "dragon-rush":("dragon","physical",100,75,0,0), "drain-punch":("fighting","physical",60,100,0,0), "drill-peck":("flying","physical",80,100,0,0),
    "dynamic-punch":("fighting","physical",100,50,0,0), "earth-power":("ground","special",90,100,0,0), "earthquake":("ground","physical",100,100,0,0),
    "egg-bomb":("normal","physical",100,75,0,0), "ember":("fire","special",40,100,0,0), "energy-ball":("grass","special",80,100,0,0),
    "extrasensory":("psychic","special",80,100,0,0), "extreme-speed":("normal","physical",80,100,2,0), "feint":("normal","physical",50,100,2,0),
    "feint-attack":("dark","physical",60,100,0,0), "fire-blast":("fire","special",120,85,0,0), "fire-fang":("fire","physical",65,95,0,0),
    "fire-punch":("fire","physical",75,100,0,0), "flame-wheel":("fire","physical",60,100,0,0), "flamethrower":("fire","special",95,100,0,0),
    "flare-blitz":("fire","physical",120,100,0,0), "flash-cannon":("steel","special",80,100,0,0), "focus-blast":("fighting","special",120,70,0,0),
    "force-palm":("fighting","physical",60,100,0,0), "fury-attack":("normal","physical",15,85,0,0), "fury-swipes":("normal","physical",18,80,0,0),
    "giga-drain":("grass","special",60,100,0,0), "gunk-shot":("poison","physical",120,70,0,0), "gust":("flying","special",40,100,0,0),
    "head-smash":("rock","physical",150,80,0,0), "headbutt":("normal","physical",70,100,0,0), "heat-wave":("fire","special",100,90,0,0),
    "horn-attack":("normal","physical",65,100,0,0), "hydro-pump":("water","special",120,80,0,0), "hyper-fang":("normal","physical",80,90,0,0),
    "hyper-voice":("normal","special",90,100,0,0), "ice-beam":("ice","special",95,100,0,0), "ice-fang":("ice","physical",65,95,0,0),
    "ice-punch":("ice","physical",75,100,0,0), "ice-shard":("ice","physical",40,100,1,0), "icicle-spear":("ice","physical",10,100,0,0),
    "iron-head":("steel","physical",80,100,0,0), "iron-tail":("steel","physical",100,75,0,0), "judgment":("normal","special",100,100,0,0),
    "karate-chop":("fighting","physical",50,100,0,1), "lava-plume":("fire","special",80,100,0,0), "leaf-blade":("grass","physical",90,100,0,1),
    "leech-life":("bug","physical",20,100,0,0), "lick":("ghost","physical",20,100,0,0), "luster-purge":("psychic","special",95,100,0,0),
    "mach-punch":("fighting","physical",40,100,1,0), "magical-leaf":("grass","special",60,100,0,0), "magnet-bomb":("steel","physical",60,100,0,0),
    "mega-drain":("grass","special",40,100,0,0), "mega-kick":("normal","physical",120,75,0,0), "mega-punch":("normal","physical",80,85,0,0),
    "megahorn":("bug","physical",120,85,0,0), "metal-claw":("steel","physical",50,95,0,0), "meteor-mash":("steel","physical",100,85,0,0),
    "mirror-shot":("steel","special",65,85,0,0), "mist-ball":("psychic","special",70,100,0,0), "mud-bomb":("ground","special",65,85,0,0),
    "muddy-water":("water","special",95,85,0,0), "needle-arm":("grass","physical",60,100,0,0), "night-slash":("dark","physical",70,100,0,1),
    "octazooka":("water","special",65,85,0,0), "ominous-wind":("ghost","special",60,100,0,0), "pay-day":("normal","physical",40,100,0,0),
    "peck":("flying","physical",35,100,0,0), "pin-missile":("bug","physical",14,85,0,0), "pluck":("flying","physical",60,100,0,0),
    "poison-fang":("poison","physical",50,100,0,0), "poison-jab":("poison","physical",80,100,0,0), "poison-sting":("poison","physical",15,100,0,0),
    "poison-tail":("poison","physical",50,100,0,1), "pound":("normal","physical",40,100,0,0), "powder-snow":("ice","special",40,100,0,0),
    "power-gem":("rock","special",70,100,0,0), "power-whip":("grass","physical",120,85,0,0), "psybeam":("psychic","special",65,100,0,0),
    "psychic":("psychic","special",90,100,0,0), "psycho-cut":("psychic","physical",70,100,0,1), "punishment":("dark","physical",60,100,0,0),
    "quick-attack":("normal","physical",40,100,1,0), "rage":("normal","physical",20,100,0,0), "rapid-spin":("normal","physical",20,100,0,0),
    "razor-leaf":("grass","physical",55,95,0,1), "rock-blast":("rock","physical",25,80,0,0), "rock-climb":("normal","physical",90,85,0,0),
    "rock-slide":("rock","physical",75,90,0,0), "rock-smash":("fighting","physical",40,100,0,0), "rock-throw":("rock","physical",50,90,0,0),
    "rolling-kick":("fighting","physical",60,85,0,0), "sacred-fire":("fire","physical",100,95,0,0), "scratch":("normal","physical",40,100,0,0),
    "secret-power":("normal","physical",70,100,0,0), "seed-bomb":("grass","physical",80,100,0,0), "seed-flare":("grass","special",120,85,0,0),
    "shadow-ball":("ghost","special",80,100,0,0), "shadow-claw":("ghost","physical",70,100,0,1), "shadow-punch":("ghost","physical",60,100,0,0),
    "shadow-sneak":("ghost","physical",40,100,1,0), "shock-wave":("electric","special",60,100,0,0), "signal-beam":("bug","special",75,100,0,0),
    "silver-wind":("bug","special",60,100,0,0), "sky-uppercut":("fighting","physical",85,90,0,0), "slam":("normal","physical",80,75,0,0),
    "slash":("normal","physical",70,100,0,1), "sludge":("poison","special",65,100,0,0), "sludge-bomb":("poison","special",90,100,0,0),
    "smog":("poison","special",20,70,0,0), "spacial-rend":("dragon","special",100,95,0,1), "spark":("electric","physical",65,100,0,0),
    "spike-cannon":("normal","physical",20,100,0,0), "steel-wing":("steel","physical",70,90,0,0), "stomp":("normal","physical",65,100,0,0),
    "stone-edge":("rock","physical",100,80,0,1), "strength":("normal","physical",80,100,0,0), "submission":("fighting","physical",80,80,0,0),
    "surf":("water","special",95,100,0,0), "swift":("normal","special",60,100,0,0), "tackle":("normal","physical",35,95,0,0),
    "take-down":("normal","physical",90,85,0,0), "thunder":("electric","special",120,70,0,0), "thunder-fang":("electric","physical",65,95,0,0),
    "thunder-punch":("electric","physical",75,100,0,0), "thunder-shock":("electric","special",40,100,0,0), "thunderbolt":("electric","special",95,100,0,0),
    "tri-attack":("normal","special",80,100,0,0), "twineedle":("bug","physical",25,100,0,0), "twister":("dragon","special",40,100,0,0),
    "u-turn":("bug","physical",70,100,0,0), "vacuum-wave":("fighting","special",40,100,1,0), "vice-grip":("normal","physical",55,100,0,0),
    "vine-whip":("grass","physical",35,100,0,0), "volt-tackle":("electric","physical",120,100,0,0), "water-gun":("water","special",40,100,0,0),
    "water-pulse":("water","special",60,100,0,0), "waterfall":("water","physical",80,100,0,0), "wing-attack":("flying","physical",60,100,0,0),
    "wood-hammer":("grass","physical",120,100,0,0), "x-scissor":("bug","physical",80,100,0,0), "zap-cannon":("electric","special",120,50,0,0),
    "zen-headbutt":("psychic","physical",80,90,0,0),
}

# Extra opponent-only moves used by Cynthia's public variants but banned from
# participant teams. They still need to be scored when she uses them.
MOVE_INFO["shadow-force"] = ("ghost", "physical", 120, 100, 0, 0)
MOVE_INFO["shadow-bone"] = ("ground", "physical", 160, 85, 0, 0)

# Full Gen 4 type chart, stored as non-1.0 multipliers only.
TYPE_CHART = {
    "normal":   {"rock": 0.5, "ghost": 0.0, "steel": 0.5},
    "fire":     {"fire": 0.5, "water": 0.5, "grass": 2.0, "ice": 2.0, "bug": 2.0, "rock": 0.5, "dragon": 0.5, "steel": 2.0},
    "water":    {"fire": 2.0, "water": 0.5, "grass": 0.5, "ground": 2.0, "rock": 2.0, "dragon": 0.5},
    "electric": {"water": 2.0, "electric": 0.5, "grass": 0.5, "ground": 0.0, "flying": 2.0, "dragon": 0.5},
    "grass":    {"fire": 0.5, "water": 2.0, "grass": 0.5, "poison": 0.5, "ground": 2.0, "flying": 0.5, "bug": 0.5, "rock": 2.0, "dragon": 0.5, "steel": 0.5},
    "ice":      {"fire": 0.5, "water": 0.5, "grass": 2.0, "ice": 0.5, "ground": 2.0, "flying": 2.0, "dragon": 2.0, "steel": 0.5},
    "fighting": {"normal": 2.0, "ice": 2.0, "poison": 0.5, "flying": 0.5, "psychic": 0.5, "bug": 0.5, "rock": 2.0, "ghost": 0.0, "dark": 2.0, "steel": 2.0},
    "poison":   {"grass": 2.0, "poison": 0.5, "ground": 0.5, "rock": 0.5, "ghost": 0.5, "steel": 0.0},
    "ground":   {"fire": 2.0, "electric": 2.0, "grass": 0.5, "poison": 2.0, "flying": 0.0, "bug": 0.5, "rock": 2.0, "steel": 2.0},
    "flying":   {"electric": 0.5, "grass": 2.0, "fighting": 2.0, "bug": 2.0, "rock": 0.5, "steel": 0.5},
    "psychic":  {"fighting": 2.0, "poison": 2.0, "psychic": 0.5, "dark": 0.0, "steel": 0.5},
    "bug":      {"fire": 0.5, "grass": 2.0, "fighting": 0.5, "poison": 0.5, "flying": 0.5, "psychic": 2.0, "ghost": 0.5, "dark": 2.0, "steel": 0.5},
    "rock":     {"fire": 2.0, "ice": 2.0, "fighting": 0.5, "ground": 0.5, "flying": 2.0, "bug": 2.0, "steel": 0.5},
    "ghost":    {"normal": 0.0, "psychic": 2.0, "ghost": 2.0, "dark": 0.5, "steel": 0.5},
    "dragon":   {"dragon": 2.0, "steel": 0.5},
    "dark":     {"fighting": 0.5, "psychic": 2.0, "ghost": 2.0, "dark": 0.5, "steel": 0.5},
    "steel":    {"fire": 0.5, "water": 0.5, "electric": 0.5, "ice": 2.0, "rock": 2.0, "steel": 0.5},
}

RECOIL_MOVES = {
    "brave-bird", "double-edge", "flare-blitz", "head-smash", "take-down",
    "submission", "volt-tackle", "wood-hammer", "jump-kick", "light-of-fire",
}
DRAIN_MOVES = {
    "giga-drain", "drain-punch", "bullet-seed", "megahorn-drain", "absorb", "mega-drain",
}
CRIT_PROB = {0: 0.0625, 1: 0.125, 2: 0.25, 3: 0.3333333, 4: 0.5}

_last_switch_turn = -10
_switch_streak = 0


def _eff(move_type, def_types):
    chart = TYPE_CHART.get((move_type or "").lower())
    if not chart:
        return 1.0
    mult = 1.0
    for dt in def_types or []:
        mult *= chart.get((dt or "").lower(), 1.0)
    return mult


def _stage(stage):
    s = int(stage or 0)
    if s > 6:
        s = 6
    elif s < -6:
        s = -6
    if s >= 0:
        return (2.0 + s) / 2.0
    return 2.0 / (2.0 - s)


def _acc_stage(stage):
    s = int(stage or 0)
    if s > 6:
        s = 6
    elif s < -6:
        s = -6
    if s >= 0:
        return (3.0 + s) / 3.0
    return 3.0 / (3.0 - s)


def _team_types(mon):
    return [str(t).lower() for t in (mon.get("types") or [])]


def _speed(mon):
    st = mon.get("stats") or {}
    spe = float(st.get("spe") or st.get("speed") or 100)
    stages = mon.get("stat_stages") or {}
    spe *= _stage(stages.get("speed", 0))
    status = str(mon.get("status") or "").lower()
    if status in ("par", "paralysis", "paralyzed"):
        spe *= 0.25
    return spe


def _opp_speed(opp, opp_stats, opp_stages):
    # Opponent observations omit raw stats, so use the exact species lookup.
    spe = float(opp_stats.get("spe") or 100)
    spe *= _stage((opp_stages or {}).get("speed", 0))
    status = str(opp.get("status") or "").lower()
    if status in ("par", "paralysis", "paralyzed"):
        spe *= 0.25
    return spe


def _opp_stats(opp):
    species = str(opp.get("species") or "").lower()
    tuple_stats = OPP_STATS.get(species)
    if tuple_stats:
        return {
            "hp": tuple_stats[0], "atk": tuple_stats[1], "def": tuple_stats[2],
            "spa": tuple_stats[3], "spd": tuple_stats[4], "spe": tuple_stats[5],
        }
    # Unknown species: conservative all-round estimate.
    return {"hp": 150, "atk": 110, "def": 100, "spa": 110, "spd": 100, "spe": 100}


def _opp_hp(opp, stats):
    pct = float(opp.get("hp_percent") or 100.0)
    return max(1.0, round(float(stats["hp"]) * pct / 100.0))


def _info(move):
    ident = str(move.get("identifier") or move.get("name") or "").lower()
    data = MOVE_INFO.get(ident)
    if data:
        return {
            "identifier": ident, "type": data[0], "category": data[1],
            "power": data[2], "accuracy": data[3], "priority": data[4],
            "crit": data[5],
        }
    return {
        "identifier": ident,
        "type": str(move.get("type") or "normal").lower(),
        "category": str(move.get("category") or "physical").lower(),
        "power": float(move.get("power") or 0),
        "accuracy": move.get("accuracy"),
        "priority": int(move.get("priority") or 0),
        "crit": 0,
    }


def _acc_prob(info, attacker_stages, defender_stages):
    acc = info.get("accuracy")
    if acc is None:
        return 1.0
    ast = int((attacker_stages or {}).get("accuracy", 0)) - int((defender_stages or {}).get("evasion", 0))
    p = (float(acc) / 100.0) * _acc_stage(ast)
    if p < 0.0:
        return 0.0
    if p > 1.0:
        return 1.0
    return p


def _damage(a_stats, a_stages, a_types, a_status, d_stats, d_stages, d_types, info, roll):
    """Exact Gen 4 Lv50 damage with integer floors at every step."""
    power = float(info.get("power") or 0)
    if power <= 0:
        return 0.0
    mtype = str(info.get("type") or "normal").lower()
    eff = _eff(mtype, d_types)
    if eff <= 0.0:
        return 0.0

    category = str(info.get("category") or "physical").lower()
    burned = str(a_status or "").lower() in ("brn", "burn", "burned")
    if category == "special":
        a = float(a_stats.get("spa") or a_stats.get("sp_atk") or 100)
        d = float(d_stats.get("spd") or d_stats.get("sp_def") or 100)
        a_stage = (a_stages or {}).get("sp_atk", 0)
        d_stage = (d_stages or {}).get("sp_def", 0)
        burned = False
    else:
        a = float(a_stats.get("atk") or 100)
        d = float(d_stats.get("def") or 100)
        a_stage = (a_stages or {}).get("attack", 0)
        d_stage = (d_stages or {}).get("defense", 0)

    a = int(a * _stage(a_stage))
    d = max(1, int(d * _stage(d_stage)))
    step1 = int(int(22.0 * power * a / d) / 50.0)
    if burned:
        step1 = int(step1 * 0.5)
    step3 = step1 + 2
    step5 = int(step3 * float(roll) / 100.0)
    if mtype in a_types:
        step5 = int(step5 * 1.5)
    return float(int(step5 * eff))


def _move_value(active, opp, opp_stats, opp_stages, move, opp_hp):
    a_stats = active.get("stats") or {}
    a_stages = active.get("stat_stages") or {}
    a_types = _team_types(active)
    d_types = _team_types(opp)
    info = _info(move)

    min_d = _damage(a_stats, a_stages, a_types, active.get("status"), opp_stats, opp_stages, d_types, info, 85)
    max_d = _damage(a_stats, a_stages, a_types, active.get("status"), opp_stats, opp_stages, d_types, info, 100)
    avg_d = _damage(a_stats, a_stages, a_types, active.get("status"), opp_stats, opp_stages, d_types, info, 93)

    cp = CRIT_PROB.get(int(info.get("crit") or 0), 0.0625)
    avg_d *= (1.0 + cp)
    acc = _acc_prob(info, a_stages, opp_stages)
    exp_d = avg_d * acc
    frac = exp_d / max(1.0, opp_hp)

    score = frac * 100.0
    if acc < 0.85:
        score -= 60.0
    elif acc >= 0.95:
        score += 8.0
    if min_d >= opp_hp and acc >= 0.90:
        score += 240.0
    elif max_d >= opp_hp and acc >= 0.70:
        score += 55.0 * acc
    if int(info.get("priority") or 0) > 0 and frac >= 0.50:
        score += 45.0
    ident = info.get("identifier", "")
    if ident in RECOIL_MOVES and min_d < opp_hp:
        score -= 18.0
    if ident in DRAIN_MOVES and min_d < opp_hp:
        score += 6.0
    if int(move.get("pp") or 0) <= 3 and min_d < opp_hp:
        score -= 10.0
    return score, frac, min_d, max_d, exp_d, info


def _incoming_fraction(opp, opp_stats, opp_stages, target):
    """Worst-case fraction of target HP lost to the opponent's next attack."""
    target_hp = max(1.0, float(target.get("current_hp") or target.get("max_hp") or 100))
    t_stats = target.get("stats") or {}
    t_stages = target.get("stat_stages") or {}
    t_types = _team_types(target)
    d_types = _team_types(opp)
    best = 0.0

    known = opp.get("known_moves") or []
    for ident in known:
        info = _info({"identifier": ident})
        d = _damage(opp_stats, opp_stages, d_types, opp.get("status"), t_stats, t_stages, t_types, info, 93)
        d *= _acc_prob(info, opp_stages, t_stages)
        if d > best:
            best = d

    # Before moves are revealed, assume 95-BP STAB of either category.
    if not known:
        for dtype in d_types:
            for category in ("physical", "special"):
                fake = {"type": dtype, "category": category, "power": 95, "accuracy": 100, "priority": 0, "crit": 0}
                d = _damage(opp_stats, opp_stages, d_types, opp.get("status"), t_stats, t_stages, t_types, fake, 93)
                if d > best:
                    best = d
    return best / target_hp


def _switch_score(mon, opp, opp_stats, opp_stages, forced):
    if mon.get("fainted") or float(mon.get("current_hp") or 0) <= 0:
        return -1e9
    m_stats = mon.get("stats") or {}
    m_stages = mon.get("stat_stages") or {}
    m_types = _team_types(mon)
    d_types = _team_types(opp)
    opp_hp = _opp_hp(opp, opp_stats)

    best_frac = 0.0
    best_min = 0.0
    best_prio = 0
    for move in mon.get("moves") or []:
        if int(move.get("pp") or 0) <= 0:
            continue
        info = _info(move)
        d = _damage(m_stats, m_stages, m_types, mon.get("status"), opp_stats, opp_stages, d_types, info, 93)
        d *= _acc_prob(info, m_stages, opp_stages)
        frac = d / max(1.0, opp_hp)
        if frac > best_frac:
            best_frac = frac
        min_d = _damage(m_stats, m_stages, m_types, mon.get("status"), opp_stats, opp_stages, d_types, info, 85)
        if min_d > best_min:
            best_min = min_d
        if int(info.get("priority") or 0) > 0:
            best_prio = 1

    incoming = _incoming_fraction(opp, opp_stats, opp_stages, mon)
    max_hp = max(1.0, float(mon.get("max_hp") or 100))
    hp_frac = float(mon.get("current_hp") or 0) / max_hp
    faster = _speed(mon) > _opp_speed(opp, opp_stats, opp_stages)

    score = best_frac * 100.0 - incoming * 100.0 * 0.85
    score += hp_frac * 25.0 + (max_hp / 200.0) * 8.0
    if faster:
        score += 18.0
    if best_prio and best_frac >= 0.35:
        score += 12.0
    if incoming >= hp_frac and best_frac < 0.90:
        score -= 130.0
    if best_min >= opp_hp:
        score += 100.0 + (80.0 if faster else 0.0)
    if forced:
        score += 500.0  # any healthy candidate beats a faint
    return score



# (opponents, our active species, target species, own HP below, opponent
# remaining at least, stay if best fraction >=, target must survive,
# target must OHKO at min roll, forced survival move list)
_TACTICAL_RULES = (
    (("espeon",), ("slaking",), ("weavile", "sneasel"), 1.01, 0, 1.0, True, False, None),
    (("garchomp",), ("alakazam",), ("weavile", "swinub", "sneasel"), 0.60, 3, 1.01, True, True, ("earthquake",)),
)

_TACTICAL_FALLBACK = {
    "espeon": ("psychic", "shadow-ball", "signal-beam"),
    "garchomp": ("earthquake", "dragon-claw", "stone-edge", "brick-break"),
}


def _max_incoming_fraction(opp, opp_stats, opp_stages, target, forced_moves=None):
    """Worst non-crit hit from the opponent as a fraction of target HP."""
    t_stats = target.get("stats") or _opp_stats(target)
    t_stages = target.get("stat_stages") or {}
    t_types = _team_types(target)
    target_hp = max(1.0, float(target.get("current_hp") or 0))
    species = str(opp.get("species") or "").lower()
    infos = []
    if forced_moves:
        for ident in forced_moves:
            infos.append(_info({"identifier": ident}))
    else:
        for move in opp.get("known_moves") or []:
            info = _info(move)
            if int(info.get("power") or 0) > 0:
                infos.append(info)
        if not infos:
            for ident in _TACTICAL_FALLBACK.get(species, ()):
                infos.append(_info({"identifier": ident}))
        if not infos:
            for dtype in _team_types(opp):
                for category in ("physical", "special"):
                    infos.append({"type": dtype, "category": category, "power": 95, "accuracy": 100, "priority": 0, "crit": 0})
    best = 0.0
    for info in infos:
        d = _damage(opp_stats, opp_stages, _team_types(opp), opp.get("status"), t_stats, t_stages, t_types, info, 100)
        if d > best:
            best = d
    return best / target_hp


def _target_can_ohko(mon, opp, opp_stats, opp_stages, opp_hp):
    """True when a PP-positive move KOs at the minimum damage roll."""
    m_stats = mon.get("stats") or _opp_stats(mon)
    m_stages = mon.get("stat_stages") or {}
    m_types = _team_types(mon)
    d_types = _team_types(opp)
    for move in mon.get("moves") or []:
        if int(move.get("pp") or 0) <= 0:
            continue
        info = _info(move)
        if int(info.get("power") or 0) <= 0:
            continue
        d = _damage(m_stats, m_stages, m_types, mon.get("status"), opp_stats, opp_stages, d_types, info, 85)
        if d >= opp_hp:
            return True
    return False


def _tactical_switch(active, opp, bench_map, switch_actions, turn,
                     last_switch_turn, state_remaining, best_frac,
                     opp_stats, opp_stages, opp_hp):
    """Narrow, damage-guarded switches; leave the rest of policy4 untouched."""
    if not switch_actions or turn - last_switch_turn < 2:
        return None, last_switch_turn
    a = str(active.get("species") or "").lower()
    o = str(opp.get("species") or "").lower()
    if not a or not o:
        return None, last_switch_turn

    cur = float(active.get("current_hp") or 0)
    mx = max(1.0, float(active.get("max_hp") or 1))
    remaining = int(state_remaining or 0)

    for opponents, actives, targets, hp_below, min_remaining, stay_frac, need_survive, need_ohko, survival_moves in _TACTICAL_RULES:
        if o not in opponents or a not in actives:
            continue
        if cur >= mx * hp_below or remaining < min_remaining:
            continue
        if best_frac >= stay_frac:
            continue

        best = None
        best_score = -1e9
        for act in switch_actions:
            mon = bench_map.get(int(act.get("index", -1)))
            if not mon:
                continue
            if str(mon.get("species") or "").lower() not in targets:
                continue
            if float(mon.get("current_hp") or 0) <= 0:
                continue
            if need_survive and _max_incoming_fraction(opp, opp_stats, opp_stages, mon, survival_moves) >= 1.0:
                continue
            if need_ohko and not _target_can_ohko(mon, opp, opp_stats, opp_stages, opp_hp):
                continue
            score = _switch_score(mon, opp, opp_stats, opp_stages, False)
            if score > best_score:
                best_score = score
                best = act
        if best is not None:
            return best, turn
    return None, last_switch_turn

def choose_move(state):
    global _last_switch_turn, _switch_streak
    try:
        legal = state.get("legal_actions") or []
        if not legal:
            return {"action": "struggle"}

        move_actions = [a for a in legal if a.get("action") == "move"]
        switch_actions = [a for a in legal if a.get("action") == "switch"]
        turn = int(state.get("turn") or 0)
        if turn <= 1:
            _last_switch_turn = -10
            _switch_streak = 0

        active = state.get("active_pokemon") or {}
        opp = state.get("opponent_active") or {}
        bench = state.get("bench") or []
        bench_map = {}
        for b in bench:
            bench_map[int(b.get("index", -1))] = b

        opp_stats = _opp_stats(opp)
        opp_stages = opp.get("stat_stages") or {}
        opp_hp = _opp_hp(opp, opp_stats)

        # Forced replacement / no usable move: pick the best healthy bench mon.
        if not move_actions:
            if switch_actions:
                best_action = switch_actions[0]
                best_score = -1e9
                for act in switch_actions:
                    idx = int(act.get("index", -1))
                    mon = bench_map.get(idx)
                    score = _switch_score(mon, opp, opp_stats, opp_stages, True) if mon else -1e8
                    if score > best_score:
                        best_score = score
                        best_action = act
                _last_switch_turn = turn
                return best_action
            for act in legal:
                if act.get("action") == "struggle":
                    return act
            return legal[0]

        best_move_action = move_actions[0]
        best_score = -1e9
        best_frac = 0.0
        own_moves = active.get("moves") or []

        for act in move_actions:
            idx = int(act.get("index", -1))
            if idx < 0 or idx >= len(own_moves):
                continue
            score, frac, _min_d, _max_d, _exp_d, _info = _move_value(
                active, opp, opp_stats, opp_stages, own_moves[idx], opp_hp
            )
            if score > best_score:
                best_score = score
                best_frac = frac
                best_move_action = act

        tactical, tactical_turn = _tactical_switch(
            active, opp, bench_map, switch_actions, turn, _last_switch_turn,
            state.get("opponent_remaining_count") or 0, best_frac,
            opp_stats, opp_stages, opp_hp
        )
        if tactical is not None:
            _last_switch_turn = tactical_turn
            return tactical

        # Proactive switch: only when walled or about to be KO'd, and never
        # two turns in a row (protects against the 200-turn stall loss).
        if switch_actions and turn - _last_switch_turn >= 2:
            my_hp = max(1.0, float(active.get("current_hp") or 100))
            my_max = max(1.0, float(active.get("max_hp") or 100))
            incoming = _incoming_fraction(opp, opp_stats, opp_stages, active)
            walled = best_frac < 0.14
            in_danger = incoming >= (my_hp / my_max) and best_frac < 0.32
            if walled or in_danger:
                best_sw = None
                best_sw_score = -1e9
                for act in switch_actions:
                    idx = int(act.get("index", -1))
                    mon = bench_map.get(idx)
                    if not mon:
                        continue
                    score = _switch_score(mon, opp, opp_stats, opp_stages, False)
                    if score > best_sw_score:
                        best_sw_score = score
                        best_sw = act
                stay_score = best_score - incoming * 100.0 * 0.5
                if best_sw is not None and best_sw_score > stay_score + 35.0:
                    _last_switch_turn = turn
                    return best_sw

        _switch_streak = 0
        return best_move_action
    except Exception:
        legal = state.get("legal_actions") or []
        for act in legal:
            if act.get("action") == "struggle":
                return act
        return legal[0] if legal else {"action": "struggle"}
