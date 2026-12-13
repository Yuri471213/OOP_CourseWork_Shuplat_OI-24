import ctypes
import os
import tkinter as tk
from tkinter import messagebox

MAX_ATTEMPTS = 6
WORD_LENGTHS = (4, 5, 6, 7)
UKRAINIAN_LETTERS = set("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя")

COLORS = {
    "bg": "#121213",
    "tile_empty": "#121213",
    "tile_border": "#3a3a3c",
    "tile_hint": "#1f3a52",
    "absent": "#3a3a3c",
    "present": "#b59f3b",
    "correct": "#538d4e",
    "text": "#ffffff",
    "muted": "#b0b0b5",
    "btn": "#272729",
}


class HintData(ctypes.Structure):
    _fields_ = [
        ("letter", ctypes.c_wchar),
        ("position", ctypes.c_int),
        ("stage", ctypes.c_int),
    ]


class WordleCoreBridge:
    """Обгортка над C++ DLL через ctypes."""

    def __init__(self, dll_path: str) -> None:
        self.lib = ctypes.CDLL(dll_path)

        self.lib.create_game.argtypes = [ctypes.c_int]
        self.lib.create_game.restype = ctypes.c_void_p

        self.lib.destroy_game.argtypes = [ctypes.c_void_p]
        self.lib.destroy_game.restype = None

        self.lib.start_new_game.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        self.lib.start_new_game.restype = ctypes.c_int

        self.lib.submit_guess.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.submit_guess.restype = ctypes.c_int

        self.lib.request_hint.argtypes = [ctypes.c_void_p]
        self.lib.request_hint.restype = HintData

        self.lib.get_game_status.argtypes = [ctypes.c_void_p]
        self.lib.get_game_status.restype = ctypes.c_int

        self.lib.get_target_word.argtypes = [ctypes.c_void_p]
        self.lib.get_target_word.restype = ctypes.c_wchar_p

        self.handle = self.lib.create_game(MAX_ATTEMPTS)

    def start_new_game(self, dict_path: str, word_length: int) -> bool:
        return bool(self.lib.start_new_game(self.handle, dict_path, word_length))

    def submit_guess(self, guess: str, word_length: int) -> tuple[int, list[int]]:
        statuses = (ctypes.c_int * word_length)()
        err = self.lib.submit_guess(self.handle, guess, statuses)
        return err, list(statuses)

    def request_hint(self) -> HintData:
        return self.lib.request_hint(self.handle)

    def get_status(self) -> int:
        return self.lib.get_game_status(self.handle)

    def get_target_word(self) -> str:
        return self.lib.get_target_word(self.handle)

    def close(self) -> None:
        if self.handle:
            self.lib.destroy_game(self.handle)
            self.handle = None


class WordleApp:
    def __init__(self, root: tk.Tk, bridge: WordleCoreBridge) -> None:
        self.root = root
        self.bridge = bridge
        self.word_length = 5
        self.current_row = 0
        self.current_guess = ""
        self.hint_slots: list[str] = []
        self.tiles: list[list[tk.Label]] = []
        self.hint_labels: list[tk.Label] = []

        self.root.title('Відгадай слово (Wordle UA)')
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)

        self._build_controls()
        self.hint_frame = tk.Frame(self.root, bg=COLORS["bg"])
        self.hint_frame.pack(pady=(4, 2))

        self.board_frame = tk.Frame(self.root, bg=COLORS["bg"])
        self.board_frame.pack(padx=20, pady=10)

        self.status_label = tk.Label(
            self.root, text="", font=("Segoe UI", 11),
            fg=COLORS["muted"], bg=COLORS["bg"], wraplength=420
        )
        self.status_label.pack(pady=(0, 14))

        self.root.bind("<Key>", self._on_key_press)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_game(self.word_length)

    def _build_controls(self) -> None:
        top = tk.Frame(self.root, bg=COLORS["bg"])
        top.pack(pady=(14, 6), padx=16)

        tk.Label(
            top, text="Довжина:", font=("Segoe UI", 11, "bold"),
            fg=COLORS["text"], bg=COLORS["bg"]
        ).pack(side=tk.LEFT, padx=(0, 6))

        for length in WORD_LENGTHS:
            tk.Button(
                top, text=str(length), width=3, font=("Segoe UI", 10, "bold"),
                bg=COLORS["btn"], fg=COLORS["text"], relief=tk.FLAT,
                command=lambda n=length: self._start_game(n)
            ).pack(side=tk.LEFT, padx=2)

        tk.Button(
            top, text="Підказка", font=("Segoe UI", 10, "bold"),
            bg="#2b5b84", fg=COLORS["text"], relief=tk.FLAT, padx=10,
            command=self._on_hint
        ).pack(side=tk.LEFT, padx=(14, 4))

        tk.Button(
            top, text="Нова гра", font=("Segoe UI", 10, "bold"),
            bg=COLORS["correct"], fg=COLORS["text"], relief=tk.FLAT, padx=10,
            command=lambda: self._start_game(self.word_length)
        ).pack(side=tk.LEFT, padx=4)

    def _start_game(self, length: int) -> None:
        dict_path = os.path.abspath(os.path.join("data", f"words_{length}.txt"))
        if not self.bridge.start_new_game(dict_path, length):
            messagebox.showerror(
                "Помилка словника",
                f"Не вдалося завантажити {dict_path}.\nСпершу запустіть fetch_words.py."
            )
            return

        self.word_length = length
        self.current_row = 0
        self.current_guess = ""
        self.hint_slots = ["_"] * length
        self._rebuild_board()
        self.status_label.config(
            text=f"Введіть українське слово з {length} літер і натисніть Enter."
        )

    def _rebuild_board(self) -> None:
        for widget in self.board_frame.winfo_children():
            widget.destroy()
        for widget in self.hint_frame.winfo_children():
            widget.destroy()

        self.hint_labels = []
        for col in range(self.word_length):
            lbl = tk.Label(
                self.hint_frame, text="_", width=3, height=1,
                font=("Segoe UI", 12, "bold"),
                bg=COLORS["tile_hint"], fg=COLORS["text"]
            )
            lbl.grid(row=0, column=col, padx=3)
            self.hint_labels.append(lbl)

        self.tiles = []
        for r in range(MAX_ATTEMPTS):
            row_tiles = []
            for c in range(self.word_length):
                lbl = tk.Label(
                    self.board_frame, text="", width=4, height=2,
                    font=("Segoe UI", 18, "bold"),
                    bg=COLORS["tile_empty"], fg=COLORS["text"],
                    highlightbackground=COLORS["tile_border"], highlightthickness=2
                )
                lbl.grid(row=r, column=c, padx=4, pady=4)
                row_tiles.append(lbl)
            self.tiles.append(row_tiles)

    def _on_key_press(self, event: tk.Event) -> None:
        if self.bridge.get_status() != 0:
            return

        if event.keysym == "BackSpace":
            self.current_guess = self.current_guess[:-1]
            self._render_current_row()
        elif event.keysym == "Return":
            self._submit_current_guess()
        elif event.char and event.char.lower() in UKRAINIAN_LETTERS:
            if len(self.current_guess) < self.word_length:
                self.current_guess += event.char.lower()
                self._render_current_row()

    def _render_current_row(self) -> None:
        for col in range(self.word_length):
            ch = self.current_guess[col].upper() if col < len(self.current_guess) else ""
            self.tiles[self.current_row][col].config(text=ch)

    def _submit_current_guess(self) -> None:
        if len(self.current_guess) < self.word_length:
            self.status_label.config(text="Замало літер! Допишіть слово.")
            return

        err, statuses = self.bridge.submit_guess(self.current_guess, self.word_length)
        if err == 3:
            self.status_label.config(text="Такого слова немає у словнику.")
            return
        if err != 0:
            return

        status_colors = {0: COLORS["absent"], 1: COLORS["present"], 2: COLORS["correct"]}
        for col, st in enumerate(statuses):
            self.tiles[self.current_row][col].config(
                bg=status_colors[st], highlightbackground=status_colors[st]
            )
            if st == 2:
                self.hint_labels[col].config(text=self.current_guess[col].upper())

        self.current_row += 1
        self.current_guess = ""

        game_status = self.bridge.get_status()
        if game_status == 1:
            self.status_label.config(text="Вітаю! Ви відгадали слово!")
        elif game_status == 2:
            target = self.bridge.get_target_word().upper()
            self.status_label.config(text=f"Спроби закінчились. Загадане слово: {target}")
        else:
            self.status_label.config(text="")

    def _on_hint(self) -> None:
        hint = self.bridge.request_hint()
        if hint.stage == 0:
            self.status_label.config(text="Усі літери вже відкрито або гра завершена.")
        elif hint.stage == 1:
            self.status_label.config(
                text=f"Підказка (етап 1): у слові є літера «{hint.letter.upper()}». "
                     f"Натисніть ще раз, щоб поставити її на місце."
            )
        elif hint.stage == 2:
            self.hint_labels[hint.position].config(text=hint.letter.upper())
            self.status_label.config(
                text=f"Підказка (етап 2): літера «{hint.letter.upper()}» "
                     f"стоїть на позиції {hint.position + 1}."
            )

    def _on_close(self) -> None:
        self.bridge.close()
        self.root.destroy()


if __name__ == "__main__":
    dll_file = os.path.abspath("WordleCore.dll")
    bridge = WordleCoreBridge(dll_file)
    root = tk.Tk()
    WordleApp(root, bridge)
    root.mainloop()