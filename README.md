# uemoa-qrcode-sdk

SDK Python pour les QR codes de paiement instantané UEMOA, conformes aux
spécifications EMVCo et BCEAO.

[PyPI](https://pypi.org/project/uemoa-qrcode-sdk/) ·
[Dépôt](https://github.com/Fabrice62-pr/Sdk_Python_QrCode) ·
Python ≥ 3.10 · Licence MIT

Portage du core Java `uemoa-qrcode-sdk-core`. Pour une même entrée, les deux SDK
produisent **la même chaîne EMVCo, caractère pour caractère** — c'est vérifié à
chaque exécution de la suite de tests contre un corpus de vecteurs exportés
depuis le Java.

Le cœur du SDK (TLV, CRC, générateurs, parser) n'a **aucune dépendance**. Seul
le rendu d'image en réclame, derrière un extra optionnel.

## Installation

```bash
pip install uemoa-qrcode-sdk           # cœur seul, zéro dépendance
pip install "uemoa-qrcode-sdk[image]"  # + rendu PNG (qrcode, Pillow)
```

### Déclarer la dépendance

**requirements.txt**

```
uemoa-qrcode-sdk[image]~=0.1.0
```

**pyproject.toml**

```toml
[project]
dependencies = [
    "uemoa-qrcode-sdk[image]~=0.1.0",
]
```

**Poetry**

```toml
[tool.poetry.dependencies]
uemoa-qrcode-sdk = { version = "~0.1.0", extras = ["image"] }
```

`~=0.1.0` accepte les correctifs (`0.1.1`, `0.1.2`…) mais refuse `0.2.0`. Pour
une application déployée en production, préférez l'épinglage strict `==0.1.0`.

## Démarrage

```python
from uemoa_qrcode import UemoaQRService, QRPaymentData, MerchantInfo

service = UemoaQRService()

qr = service.generate_qr_data(
    QRPaymentData(
        merchant_info=MerchantInfo(
            alias="test-123",
            name="TEST SHOP",
            city="Abidjan",
            country_code="CI",
        ),
    )
)
# 00020101021136280012int.bceao.pi0108test-1235204000053039525802CI5909TEST SHOP6007Abidjan63049EF3
```

`UemoaQRService` est **sans état et immuable**. Créez une instance au démarrage
de l'application et partagez-la entre threads : aucune synchronisation n'est
nécessaire.

## Les trois types de QR code

### Statique — marchand

Affiché en caisse ou imprimé, réutilisable pour tout paiement. Le montant est
optionnel : sans lui, le payeur le saisit.

```python
from decimal import Decimal

qr = service.generate_static_qr(
    QRPaymentData(
        merchant_info=MerchantInfo(
            alias="test-456",
            name="RESTO TEST",
            city="Yamoussoukro",
            country_code="CI",
        ),
        amount=Decimal("5000"),
        transaction_id="TX-2026-0001",
    )
)
```

Le montant accepte un `Decimal`, un `int` ou une chaîne. **Les `float` sont
refusés** : un binaire flottant ne représente pas exactement un montant
monétaire.

### Dynamique — une transaction unique

```python
from uemoa_qrcode import MerchantChannel

qr = service.generate_dynamic_qr(
    QRPaymentData(
        dynamic_url="pi.psp-ci.com/t/9f3a2b",
        amount=15_000,
        merchant_channel=MerchantChannel.DYNAMIC_ECOMMERCE_WEB,
    )
)
```

Le compte est désigné soit par une URL de PSP, soit par un alias marchand. Si
les deux sont fournis, **l'URL l'emporte**. En l'absence de canal explicite, le
canal 500 (*QR dynamique sur site*) est injecté.

> L'URL doit être préfixée par `pi.` pour être reconnue comme telle à la
> relecture. Voir *Divergences* plus bas.

### P2P — transfert entre particuliers

```python
qr = service.generate_p2p_qr(
    QRPaymentData(
        merchant_info=MerchantInfo(
            alias="p2p-aicha",
            name="AICHA DIALLO",
            city="Bamako",
            country_code="ML",
        ),
    )
)
```

Le nom est facultatif : absent ou vide, il est masqué par `XXX`. Le canal 731
est imposé, même si un autre est fourni. Les champs `bill_reference` et
`subscription_id` sont ignorés — ils n'ont pas de sens pour un transfert entre
particuliers.

## Lecture

```python
data = service.parse_qr_code(qr)

data.type              # QRType.STATIC | DYNAMIC | P2P
data.amount            # Decimal("5000") ou None
data.merchant_info     # MerchantInfo(...) ou None
data.transaction_id    # "TX-2026-0001" ou None
data.merchant_channel  # MerchantChannel.STATIC_INVOICE ou None
data.dynamic_url       # "pi.psp-ci.com/t/9f3a2b" ou None
data.additional_data   # {"05": "..."} — sous-champs non standard
```

Le CRC est vérifié à la lecture. Un QR code altéré, tronqué, ou dont le champ
CRC n'occupe pas la position terminale lève `QRParsingError`.

### Prédicat et diagnostic

```python
service.validate_qr_code(qr)     # True / False, ne lève jamais
service.get_qr_code_details(qr)  # dict sérialisable en JSON
```

`get_qr_code_details` ne lève jamais non plus : en cas d'échec il retourne
`{"valid": False, "error": "..."}`. Sur un QR valide :

```python
{
    "valid": True,
    "type": "STATIC",
    "merchant": {
        "alias": "sn-marchand-9",
        "name": "PHARMACIE PLATEAU",
        "city": "Dakar",
        "country": "SN",
    },
    "amount": "3500",                # chaîne : un Decimal n'est pas sérialisable
    "transactionId": "TX-000123",
    "billReference": "FACT-2026-777",
    "subscriptionId": "SUB-42",
    "channel": {"code": 131, "description": "QR statique sur facture"},
}
```

Les clés absentes du QR code sont omises du dictionnaire.

## Image

```python
service.generate_qr_image_bytes(data)   # bytes PNG
service.generate_qr_image(data)         # chaîne Base64, prête pour du HTTP
service.save_qr_image(data, "qr.png")   # écrit sur disque, retourne le Path
```

Les trois acceptent aussi bien un `QRPaymentData` qu'une chaîne EMVCo déjà
construite.

Le rendu utilise le niveau de correction d'erreur **L** et des modules alignés
sur des pixels entiers, pour reproduire le comportement de ZXing côté Java.

Sans l'extra `[image]`, ces méthodes lèvent `QRImageGenerationError` avec la
commande d'installation à exécuter.

## Configuration

```python
from uemoa_qrcode import UemoaQRConfig, UemoaQRService

service = UemoaQRService(
    UemoaQRConfig(
        qr_image_size=512,
        qr_image_margin=4,
        validate_crc=True,
    )
)
```

| Paramètre | Défaut | Rôle |
|---|---|---|
| `payload_format_indicator` | `"01"` | Tag 00, fixé par EMVCo |
| `merchant_category_code` | `"0000"` | Tag 52, valeur BCEAO pour tous les marchands |
| `currency_code` | `"952"` | Tag 53, XOF |
| `bceao_prefix` | `"int.bceao.pi"` | Sous-champ 00 du tag 36 |
| `default_country_code` | `"CI"` | Pays appliqué à défaut |
| `validate_crc` | `True` | Vérifier le CRC à la lecture |
| `qr_image_size` | `300` | Côté de l'image, en pixels |
| `qr_image_margin` | `1` | Quiet zone, en modules |
| `image_format` | `"PNG"` | Format de sortie |

`UemoaQRConfig` est une dataclass **immuable**, donc partageable entre threads.

> `qr_image_margin` vaut `1` pour rester aligné sur le core Java, alors que la
> norme ISO/IEC 18004 exige `4`. Une marge insuffisante dégrade la lecture par
> certains scanners : passez à `4` si vous n'avez pas besoin d'images
> identiques à celles du SDK Java.

## Référence

### Canaux marchands

| Constante | Code | Description |
|---|---|---|
| `STATIC_ONSITE` | 100 | QR statique sur site |
| `STATIC_WITH_AMOUNT` | 110 | QR statique avec montant |
| `STATIC_WITH_TXID` | 120 | QR statique avec ID transaction |
| `STATIC_INVOICE` | 131 | QR statique sur facture |
| `DYNAMIC_ONSITE` | 500 | QR dynamique sur site |
| `DYNAMIC_ECOMMERCE_WEB` | 521 | QR dynamique e-commerce Web |
| `DYNAMIC_ECOMMERCE_APP` | 522 | QR dynamique e-commerce App |
| `P2P_STATIC` | 731 | QR statique pour particulier |

`MerchantChannel.from_code(131)` retrouve la constante depuis un code, et
retourne `None` si le code est inconnu — un canal non reconnu n'empêche jamais
la lecture d'un QR.

### Pays acceptés

Les huit États membres de l'UEMOA : `BJ`, `BF`, `CI`, `GW`, `ML`, `NE`, `SN`,
`TG`. Tout autre code lève `QRValidationError`.

### Règles de validation

Appliquées automatiquement à chaque génération.

| Champ | Contrainte |
|---|---|
| `merchant_info.alias` | Obligatoire, non vide |
| `merchant_info.name` | Obligatoire (facultatif en P2P), 25 caractères max |
| `merchant_info.city` | Obligatoire, 15 caractères max |
| `merchant_info.country_code` | 2 lettres, membre de l'UEMOA |
| `amount` | Strictement positif, **sans décimales** (le XOF n'a pas de sous-unité) |
| `transaction_id`, `bill_reference`, `subscription_id` | `^[A-Za-z0-9-]{1,25}$`, ou `None` |
| Clés de `additional_data` | Exactement deux chiffres |
| Tout champ texte | Représentable en ISO-8859-1 |

Pour valider sans générer :

```python
from uemoa_qrcode import validator

validator.validate(data)  # lève QRValidationError à la première violation
```

`QRValidationError` porte un attribut `field` qui nomme le champ fautif — utile
pour remonter l'erreur vers le bon champ de formulaire :

```python
try:
    service.generate_qr_data(data)
except QRValidationError as exc:
    print(exc.field)  # "merchant_info.country_code"
```

### Tags EMVCo produits

| Tag | Contenu |
|---|---|
| `00` | Indicateur de format (`01`) |
| `01` | Méthode d'initiation : `11` statique, `12` dynamique |
| `36` | Compte marchand — sous-champs `00` (préfixe BCEAO), `01` (alias) ou `02` (URL) |
| `52` | Code catégorie marchand |
| `53` | Devise (`952`) |
| `54` | Montant, si présent |
| `58` | Code pays |
| `59` | Nom |
| `60` | Ville |
| `62` | Données additionnelles — `01` transaction, `02` facture, `03` abonnement, `11` canal |
| `63` | CRC16-CCITT, toujours terminal |

Les tags sont émis dans l'ordre croissant de leur identifiant, sous-champs
compris. Cet ordre est **normatif** : c'est lui qui rend le CRC reproductible
d'une implémentation à l'autre.

### API bas niveau

Les générateurs s'utilisent aussi sans la façade :

```python
from uemoa_qrcode import StaticQRGenerator, QRParser

generator = StaticQRGenerator()
parser = QRParser()
```

Et les modules purs sont accessibles pour un usage direct :

```python
from uemoa_qrcode import crc, emv

crc.calculate("0002010102116304")   # "AD0A" — CRC de cette charge utile
crc.validate(qr)                    # True / False, ne lève jamais

emv.format_field("53", "952")       # "5303952"
emv.parse_all_fields(qr)            # [EMVField(id="00", value="01"), ...]
emv.fields_to_map(emv.parse_all_fields(qr))["59"]   # le nom du marchand
```

`crc` et `emv` n'ont aucune dépendance et ne connaissent rien au domaine
métier : ils sont réutilisables pour tout QR code EMVCo, pas seulement UEMOA.

## Erreurs

| Exception | Cause |
|---|---|
| `QRValidationError` | Donnée d'entrée non conforme aux règles EMVCo / BCEAO |
| `QRParsingError` | QR code illisible, CRC absent ou invalide |
| `QRImageGenerationError` | Échec du rendu, ou extra `[image]` non installé |

Les trois dérivent de `UemoaQRError`, qui permet de tout filtrer d'un seul
`except` :

```python
from uemoa_qrcode import UemoaQRError

try:
    service.generate_qr_data(data)
except UemoaQRError as exc:
    logger.error("Échec de génération : %s", exc)
```

## Conformité au core Java

Trois invariants garantissent l'interopérabilité entre les portages Java, Python
et JavaScript :

1. **CRC16-CCITT** (polynôme `0x1021`, init `0xFFFF`) calculé sur les octets
   **ISO-8859-1** — jamais UTF-8, jamais l'encodage par défaut de la plateforme.
2. **Ordre canonique des tags**, croissant, y compris pour les sous-champs du
   tag 62.
3. **Longueurs TLV en octets**, pas en caractères.

Le fichier `tests/vectors/golden.json` contient les vecteurs de référence
exportés depuis le core Java. `test_generation_matches_java` les rejoue tous à
chaque exécution : toute divergence d'un seul caractère fait échouer la suite.

### Divergences volontaires avec le core Java

Le portage corrige des comportements du Java qui produisaient des QR codes
incohérents. Ces écarts sont documentés et testés.

| Situation | Core Java | Ce SDK |
|---|---|---|
| Montant à décimales en XOF | Émet `54075000.50` | `QRValidationError` |
| Caractère hors Latin-1 | CRC calculé sur `?`, incohérent avec la charge utile | `QRValidationError` |
| CRC absent ou hors position finale | Vérification silencieusement ignorée | `QRParsingError` |
| Longueur TLV d'un caractère multi-octets | Comptée en caractères, donc fausse | Comptée en octets |
| Générateurs | Singletons Spring à état mutable, non thread-safe | Sans état, réentrants |
| `generate_static_qr` et variantes | Modifient l'objet de l'appelant | Travaillent sur une copie |

Une asymétrie du Java est en revanche **conservée** : une URL dynamique sans le
préfixe `pi.` est bien générée, mais le parser ne la restitue pas dans
`dynamic_url` — elle réapparaît alors comme un simple alias. Le vecteur
`dynamic-url-without-pi-prefix` documente ce comportement.

## Développement

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[image,dev]"

.venv/Scripts/python -m pytest          # 322 tests
.venv/Scripts/python -m ruff check src tests
.venv/Scripts/python -m mypy
```

Sous Linux ou macOS, remplacez `.venv/Scripts/` par `.venv/bin/`.

Le corpus de référence ne s'édite pas à la main : il est régénéré depuis le
core Java, par un harness de test dédié.

```bash
mvn test -Dtest=GoldenVectorExporter \
    -Dgolden.output=<chemin>/tests/vectors/golden.json
```

Toute évolution du format doit partir de là : on modifie le core Java, on
régénère le corpus, puis on aligne les portages jusqu'à ce que la suite repasse
au vert.

## Licence

MIT — voir [LICENSE](LICENSE).
