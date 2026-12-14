import struct
import zlib
from typing import Dict, List, Tuple

# Valeur de statut d'un DTC actif dans le fichier démo
DTC_ACTIVE = 0x05


class TuneEngine:
    # Nom lisible de chaque solution
    SOLUTION_LABELS = {
        "adblue_off": "AdBlue (SCR)",
        "egr_off": "EGR",
        "dpf_off": "FAP/DPF",
    }

    def __init__(self):
        self.original_data: bytes = b''
        self.modified_data: bytearray = bytearray()
        self.file_size: int = 0
        self.info: Dict[str, str] = {}
        self.is_mock = False  # Pour savoir si on travaille sur un faux fichier

        # BASE DE DONNÉES DE RECETTES (simulée, uniquement pour le fichier démo)
        self.patch_db = {
            "MOCK_BOSCH_EDC17": {
                "adblue_off": {
                    "flags": [
                        {"offset": 0x100, "value": b'\x00', "desc": "SCR System Disable"}
                    ],
                    "dtc_map": [
                        {"dtc_code": "P20E8", "offset_status": 0x200, "new_status": 0x00,
                         "desc": "Pression du réactif réducteur trop faible"},
                        {"dtc_code": "P204F", "offset_status": 0x201, "new_status": 0x00,
                         "desc": "Performance du système de réactif réducteur"},
                        {"dtc_code": "P2201", "offset_status": 0x202, "new_status": 0x00,
                         "desc": "Capteur NOx - plage/performance"}
                    ]
                },
                "egr_off": {
                    "flags": [
                        {"offset": 0x105, "value": b'\x00', "desc": "EGR Valve Disable"}
                    ],
                    "dtc_map": [
                        {"dtc_code": "P0401", "offset_status": 0x210, "new_status": 0x00,
                         "desc": "Débit EGR insuffisant"},
                        {"dtc_code": "P0403", "offset_status": 0x211, "new_status": 0x00,
                         "desc": "Circuit de commande vanne EGR"}
                    ]
                },
                "dpf_off": {
                    "flags": [
                        {"offset": 0x110, "value": b'\x00', "desc": "DPF Regeneration Disable"}
                    ],
                    "dtc_map": [
                        {"dtc_code": "P2002", "offset_status": 0x220, "new_status": 0x00,
                         "desc": "Efficacité du filtre à particules sous le seuil"}
                    ]
                }
            }
        }

    # ------------------------------------------------------------------ fichiers

    def create_mock_file(self) -> Tuple[bool, str]:
        """Génère un faux fichier ECU de 4KB pour tester sans vrai fichier."""
        size = 4096
        data = bytearray(size)

        # 1. Signature Header
        data[0:5] = b'BOSCH'
        data[10:18] = b'EDC17C64'

        # 2. Initialiser les Flags à 1 (Activé)
        data[0x100] = 0x01  # AdBlue Flag
        data[0x105] = 0x01  # EGR Flag
        data[0x110] = 0x01  # DPF Flag

        # 3. Initialiser les DTC Status (Active/Tested)
        for off in (0x200, 0x201, 0x202, 0x210, 0x211, 0x220):
            data[off] = DTC_ACTIVE

        # 4. Faux checksum CRC32 dans les 4 derniers octets
        checksum = zlib.crc32(data[:-4]) & 0xFFFFFFFF
        struct.pack_into('<I', data, size - 4, checksum)

        self.original_data = bytes(data)
        self.modified_data = bytearray(data)
        self.file_size = size
        self.info = {
            'make': 'Bosch (Mock)',
            'hw_id': 'MOCK_BOSCH_EDC17',
            'sw_id': 'SIMULATED_V1.0'
        }
        self.is_mock = True
        return True, "Fichier de démonstration créé (4KB)."

    def load_file(self, file_path: str) -> Tuple[bool, str]:
        """Charge un fichier BIN (seul le fichier démo est supporté)."""
        try:
            with open(file_path, 'rb') as f:
                self.original_data = f.read()
            self.modified_data = bytearray(self.original_data)
            self.file_size = len(self.original_data)
            self.info = {}

            # Seuls les fichiers démo générés par ce programme sont reconnus
            if self.original_data[:5] == b'BOSCH' and self.original_data[10:18] == b'EDC17C64' \
                    and self.file_size == 4096:
                self.info['hw_id'] = 'MOCK_BOSCH_EDC17'
                self.info['make'] = 'Bosch (Mock)'
            else:
                self.info['hw_id'] = 'UNKNOWN'
                self.info['make'] = 'Unknown'

            self.is_mock = False
            return True, f"Fichier chargé: {self.file_size} bytes."
        except Exception as e:
            return False, str(e)

    def save_modified(self, file_path: str) -> Tuple[bool, str]:
        try:
            with open(file_path, 'wb') as f:
                f.write(self.modified_data)
            return True, f"Sauvegardé : {file_path}"
        except Exception as e:
            return False, str(e)

    def reset(self) -> Tuple[bool, str]:
        """Annule toutes les modifications (retour au fichier d'origine)."""
        if self.file_size == 0:
            return False, "Aucun fichier chargé."
        self.modified_data = bytearray(self.original_data)
        return True, "Toutes les modifications ont été annulées."

    # ------------------------------------------------------------------ checksum

    def _update_checksum(self):
        """Recalcule le faux checksum CRC32 stocké dans les 4 derniers octets."""
        if self.file_size < 4:
            return
        checksum = zlib.crc32(self.modified_data[:-4]) & 0xFFFFFFFF
        struct.pack_into('<I', self.modified_data, self.file_size - 4, checksum)

    # ------------------------------------------------------------------ DTC

    def _recipes(self) -> Dict:
        return self.patch_db.get(self.info.get('hw_id', 'UNKNOWN'), {})

    def _find_dtc(self, code: str):
        for sol_name, recipe in self._recipes().items():
            for dtc in recipe.get("dtc_map", []):
                if dtc["dtc_code"] == code:
                    return sol_name, dtc
        return None, None

    def get_dtc_list(self) -> List[Dict]:
        """Liste de tous les DTC connus pour le calculateur chargé, avec leur état."""
        result = []
        for sol_name, recipe in self._recipes().items():
            for dtc in recipe.get("dtc_map", []):
                off = dtc["offset_status"]
                if off >= self.file_size:
                    continue
                original = self.original_data[off]
                current = self.modified_data[off]
                result.append({
                    "code": dtc["dtc_code"],
                    "desc": dtc.get("desc", ""),
                    "system": self.SOLUTION_LABELS.get(sol_name, sol_name),
                    "offset": off,
                    "original": original,
                    "current": current,
                    "enabled": current != dtc["new_status"],
                })
        return result

    def set_dtc_enabled(self, code: str, enabled: bool) -> Tuple[bool, str]:
        """Active ou désactive manuellement un seul DTC."""
        sol_name, dtc = self._find_dtc(code)
        if dtc is None:
            return False, f"DTC {code} inconnu pour ce calculateur."
        off = dtc["offset_status"]
        if off >= self.file_size:
            return False, f"Offset 0x{off:X} hors du fichier."

        if enabled:
            original = self.original_data[off]
            value = original if original != dtc["new_status"] else DTC_ACTIVE
        else:
            value = dtc["new_status"]

        old = self.modified_data[off]
        self.modified_data[off] = value
        self._update_checksum()
        state = "réactivé" if enabled else "désactivé"
        return True, f"{code} {state} (0x{off:X} : 0x{old:02X} -> 0x{value:02X})."

    # ------------------------------------------------------------------ solutions

    def apply_solution(self, solution_name: str) -> Tuple[bool, str, List[str]]:
        """Applique une solution. Retourne (ok, message, liste des DTC désactivés)."""
        recipes = self._recipes()
        if not recipes:
            return False, f"Calculateur non supporté ({self.info.get('hw_id', 'UNKNOWN')}).", []
        recipe = recipes.get(solution_name)
        if recipe is None:
            return False, f"Solution '{solution_name}' inconnue.", []

        changes = 0
        for flag in recipe.get("flags", []):
            off, val = flag["offset"], flag["value"]
            if off + len(val) > self.file_size:
                return False, f"Offset 0x{off:X} hors du fichier.", []
            self.modified_data[off:off + len(val)] = val
            changes += 1

        removed = []
        for dtc in recipe.get("dtc_map", []):
            off = dtc["offset_status"]
            if off >= self.file_size:
                return False, f"Offset 0x{off:X} hors du fichier.", []
            if self.modified_data[off] != dtc["new_status"]:
                removed.append(dtc["dtc_code"])
            self.modified_data[off] = dtc["new_status"]
            changes += 1

        self._update_checksum()
        return True, f"{changes} octet(s) modifié(s).", removed
