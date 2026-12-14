import struct
import zlib
from typing import Dict, Tuple


class TuneEngine:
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
                        {"dtc_code": "P20E8", "offset_status": 0x200, "new_status": 0x00},
                        {"dtc_code": "P204F", "offset_status": 0x201, "new_status": 0x00},
                        {"dtc_code": "P2201", "offset_status": 0x202, "new_status": 0x00}
                    ]
                },
                "egr_off": {
                    "flags": [
                        {"offset": 0x105, "value": b'\x00', "desc": "EGR Valve Disable"}
                    ],
                    "dtc_map": [
                        {"dtc_code": "P0401", "offset_status": 0x210, "new_status": 0x00},
                        {"dtc_code": "P0403", "offset_status": 0x211, "new_status": 0x00}
                    ]
                },
                "dpf_off": {
                    "flags": [
                        {"offset": 0x110, "value": b'\x00', "desc": "DPF Regeneration Disable"}
                    ],
                    "dtc_map": [
                        {"dtc_code": "P2002", "offset_status": 0x220, "new_status": 0x00}
                    ]
                }
            }
        }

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

        # 3. Initialiser les DTC Status à 0x05 (Active/Tested)
        data[0x200] = 0x05
        data[0x201] = 0x05
        data[0x202] = 0x05
        data[0x210] = 0x05
        data[0x211] = 0x05
        data[0x220] = 0x05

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

    def _update_checksum(self):
        """Recalcule le faux checksum CRC32 stocké dans les 4 derniers octets."""
        if self.file_size < 4:
            return
        checksum = zlib.crc32(self.modified_data[:-4]) & 0xFFFFFFFF
        struct.pack_into('<I', self.modified_data, self.file_size - 4, checksum)

    def apply_solution(self, solution_name: str) -> Tuple[bool, str]:
        hw_id = self.info.get('hw_id', 'UNKNOWN')
        recipes = self.patch_db.get(hw_id)
        if recipes is None:
            return False, f"Calculateur non supporté ({hw_id})."
        recipe = recipes.get(solution_name)
        if recipe is None:
            return False, f"Solution '{solution_name}' inconnue."

        changes = 0
        for flag in recipe.get("flags", []):
            off, val = flag["offset"], flag["value"]
            if off + len(val) > self.file_size:
                return False, f"Offset 0x{off:X} hors du fichier."
            self.modified_data[off:off + len(val)] = val
            changes += 1

        for dtc in recipe.get("dtc_map", []):
            off = dtc["offset_status"]
            if off >= self.file_size:
                return False, f"Offset 0x{off:X} hors du fichier."
            self.modified_data[off] = dtc["new_status"]
            changes += 1

        self._update_checksum()
        return True, f"{changes} octet(s) modifié(s)."

    def save_modified(self, file_path: str) -> Tuple[bool, str]:
        try:
            with open(file_path, 'wb') as f:
                f.write(self.modified_data)
            return True, f"Sauvegardé : {file_path}"
        except Exception as e:
            return False, str(e)
