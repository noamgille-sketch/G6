import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QLabel, QCheckBox,
                             QGroupBox, QTextEdit, QFileDialog, QSplitter,
                             QTableWidget, QTableWidgetItem, QHeaderView,
                             QAbstractItemView)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from engine import TuneEngine

# Colonnes du tableau des DTC
COL_ACTIVE, COL_CODE, COL_DESC, COL_SYSTEM, COL_OFFSET, COL_STATUS = range(6)
HEADERS = ["Actif", "Code", "Description", "Système", "Offset", "Statut"]

COLOR_REMOVED = QColor("#5a1e1e")   # supprimé par la dernière modification
COLOR_MANUAL = QColor("#5a4a1e")    # désactivé à la main
COLOR_ACTIVE_TXT = QColor("#00c853")
COLOR_OFF_TXT = QColor("#ff5252")
COLOR_MANUAL_TXT = QColor("#ffab40")


class DaVinciLite(QMainWindow):
    def __init__(self):
        super().__init__()
        self.engine = TuneEngine()
        self.setWindowTitle("DaVinci Lite - Prototype")
        self.setGeometry(100, 100, 1300, 650)

        # Pourquoi chaque DTC est désactivé : "auto:<système>" ou "manuel"
        self.dtc_reason = {}
        # DTC supprimés lors du dernier clic sur "Appliquer"
        self.last_removed = set()
        # Évite de réagir aux changements faits par le programme lui-même
        self._updating_table = False

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        # --- Panneau Gauche : Contrôles ---
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)

        btn_load = QPushButton("Charger un fichier .BIN")
        btn_load.clicked.connect(self.load_file)
        left_layout.addWidget(btn_load)

        btn_mock = QPushButton("Créer Fichier Démo (Sans fichier)")
        btn_mock.clicked.connect(self.create_demo)
        btn_mock.setStyleSheet("background-color: #444; color: white;")
        left_layout.addWidget(btn_mock)

        sol_group = QGroupBox("Solutions One-Click")
        sol_layout = QVBoxLayout()

        self.chk_adblue = QCheckBox("Suppression AdBlue (SCR)")
        self.chk_egr = QCheckBox("Suppression EGR")
        self.chk_dpf = QCheckBox("Suppression FAP/DPF")
        sol_layout.addWidget(self.chk_adblue)
        sol_layout.addWidget(self.chk_egr)
        sol_layout.addWidget(self.chk_dpf)

        btn_apply = QPushButton("APPLIQUER LES MODIFICATIONS")
        btn_apply.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 10px;")
        btn_apply.clicked.connect(self.apply_changes)
        sol_layout.addWidget(btn_apply)

        sol_group.setLayout(sol_layout)
        left_layout.addWidget(sol_group)

        btn_reset = QPushButton("Annuler toutes les modifications")
        btn_reset.clicked.connect(self.reset_changes)
        left_layout.addWidget(btn_reset)

        btn_save = QPushButton("Sauvegarder le fichier modifié")
        btn_save.clicked.connect(self.save_file)
        left_layout.addWidget(btn_save)

        left_layout.addStretch()

        # --- Panneau Central : Liste des DTC ---
        center_panel = QWidget()
        center_layout = QVBoxLayout(center_panel)

        lbl_dtc = QLabel("Codes défaut (DTC)")
        lbl_dtc.setStyleSheet("font-weight: bold;")
        center_layout.addWidget(lbl_dtc)

        self.dtc_table = QTableWidget(0, len(HEADERS))
        self.dtc_table.setHorizontalHeaderLabels(HEADERS)
        self.dtc_table.verticalHeader().setVisible(False)
        self.dtc_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dtc_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dtc_table.setStyleSheet("QTableWidget { background-color: #1e1e1e; color: #ddd; "
                                     "gridline-color: #333; } "
                                     "QHeaderView::section { background-color: #2d2d2d; color: #ddd; }")
        header = self.dtc_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_DESC, QHeaderView.ResizeMode.Stretch)
        self.dtc_table.itemChanged.connect(self.on_dtc_toggled)
        center_layout.addWidget(self.dtc_table)

        self.lbl_dtc_info = QLabel("Cochez / décochez la case « Actif » pour activer ou désactiver un DTC.")
        self.lbl_dtc_info.setStyleSheet("color: #888;")
        center_layout.addWidget(self.lbl_dtc_info)

        # --- Panneau Droit : Logs et Infos ---
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)

        self.lbl_status = QLabel("Prêt. Chargez un fichier ou créez une démo.")
        self.lbl_status.setStyleSheet("font-weight: bold; color: #aaa;")
        right_layout.addWidget(self.lbl_status)

        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setStyleSheet("background-color: #1e1e1e; color: #00ff00; font-family: monospace;")
        right_layout.addWidget(self.log_area)

        # Assemblage
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(center_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 1)
        splitter.setSizes([250, 650, 400])
        main_layout.addWidget(splitter)

    # ------------------------------------------------------------------ utils

    def log(self, msg):
        self.log_area.append(f"> {msg}")

    def refresh_dtc_table(self):
        """Redessine le tableau des DTC à partir de l'état du moteur."""
        self._updating_table = True
        dtcs = self.engine.get_dtc_list()
        self.dtc_table.setRowCount(len(dtcs))

        for row, d in enumerate(dtcs):
            code = d["code"]
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked if d["enabled"] else Qt.CheckState.Unchecked)
            chk.setData(Qt.ItemDataRole.UserRole, code)

            items = [
                chk,
                QTableWidgetItem(code),
                QTableWidgetItem(d["desc"]),
                QTableWidgetItem(d["system"]),
                QTableWidgetItem(f"0x{d['offset']:04X}  (0x{d['current']:02X})"),
            ]

            reason = self.dtc_reason.get(code, "")
            if d["enabled"]:
                status = QTableWidgetItem("Actif")
                status.setForeground(COLOR_ACTIVE_TXT)
                bg = None
            elif reason == "manuel":
                status = QTableWidgetItem("Désactivé manuellement")
                status.setForeground(COLOR_MANUAL_TXT)
                bg = COLOR_MANUAL
            else:
                system = reason.split(":", 1)[1] if reason.startswith("auto:") else d["system"]
                status = QTableWidgetItem(f"Supprimé ({system})")
                status.setForeground(COLOR_OFF_TXT)
                bg = COLOR_REMOVED if code in self.last_removed else None
            items.append(status)

            for col, item in enumerate(items):
                if col != COL_ACTIVE:
                    item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
                if bg is not None:
                    item.setBackground(bg)
                if code in self.last_removed:
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                self.dtc_table.setItem(row, col, item)

        active = sum(1 for d in dtcs if d["enabled"])
        if dtcs:
            self.lbl_dtc_info.setText(f"{len(dtcs)} DTC — {active} actif(s), {len(dtcs) - active} désactivé(s). "
                                      "Cochez / décochez « Actif » pour modifier à la main.")
        else:
            self.lbl_dtc_info.setText("Aucun DTC connu pour ce fichier.")
        self._updating_table = False

    # ------------------------------------------------------------------ actions

    def create_demo(self):
        success, msg = self.engine.create_mock_file()
        self.dtc_reason.clear()
        self.last_removed.clear()
        self.lbl_status.setText(msg)
        self.log(msg)
        self.log("--- MODE DÉMO ACTIVÉ ---")
        self.log("Offsets simulés :")
        self.log("AdBlue Flag @ 0x100 | DTCs @ 0x200-0x202")
        self.log("EGR Flag @ 0x105 | DTCs @ 0x210-0x211")
        self.log("DPF Flag @ 0x110 | DTCs @ 0x220")
        self.refresh_dtc_table()

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir BIN", "", "Binary Files (*.bin)")
        if path:
            success, msg = self.engine.load_file(path)
            self.dtc_reason.clear()
            self.last_removed.clear()
            self.lbl_status.setText(msg)
            self.log(msg)
            if success:
                self.log(f"Calculateur : {self.engine.info.get('make')} ({self.engine.info.get('hw_id')})")
            self.refresh_dtc_table()

    def apply_changes(self):
        if self.engine.file_size == 0:
            self.log("ERREUR: Aucun fichier chargé.")
            return

        selected = [
            (self.chk_adblue, "adblue_off", "AdBlue"),
            (self.chk_egr, "egr_off", "EGR"),
            (self.chk_dpf, "dpf_off", "DPF"),
        ]

        applied = False
        self.last_removed = set()
        for chk, sol, tag in selected:
            if not chk.isChecked():
                continue
            ok, msg, removed = self.engine.apply_solution(sol)
            self.log(f"[{tag}] {msg}")
            if not ok:
                continue
            applied = True
            label = TuneEngine.SOLUTION_LABELS.get(sol, sol)
            for code in removed:
                self.dtc_reason[code] = f"auto:{label}"
                self.last_removed.add(code)
            if removed:
                self.log(f"[{tag}] DTC supprimés : {', '.join(removed)}")
            else:
                self.log(f"[{tag}] Aucun nouveau DTC (déjà désactivés).")

        if not applied:
            self.log("Aucune option sélectionnée.")
        else:
            self.log("Checksum recalculé automatiquement.")
            self.lbl_status.setText(f"{len(self.last_removed)} DTC supprimé(s) — en rouge dans la liste.")
        self.refresh_dtc_table()

    def on_dtc_toggled(self, item: QTableWidgetItem):
        if self._updating_table or item.column() != COL_ACTIVE:
            return
        code = item.data(Qt.ItemDataRole.UserRole)
        enabled = item.checkState() == Qt.CheckState.Checked
        ok, msg = self.engine.set_dtc_enabled(code, enabled)
        self.log(f"[Manuel] {msg}")
        if ok:
            self.last_removed.discard(code)
            if enabled:
                self.dtc_reason.pop(code, None)
            else:
                self.dtc_reason[code] = "manuel"
            self.log("Checksum recalculé automatiquement.")
        self.refresh_dtc_table()

    def reset_changes(self):
        ok, msg = self.engine.reset()
        self.log(msg)
        if ok:
            self.dtc_reason.clear()
            self.last_removed.clear()
            self.lbl_status.setText(msg)
        self.refresh_dtc_table()

    def save_file(self):
        if self.engine.file_size == 0:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Sauvegarder", "modif.bin", "Binary Files (*.bin)")
        if path:
            ok, msg = self.engine.save_modified(path)
            self.log(msg if ok else f"ERREUR: {msg}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = DaVinciLite()
    window.show()
    sys.exit(app.exec())
