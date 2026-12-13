import ctypes
import os
import random
import time

WORD_LENGTHS = (4, 5, 6, 7)
LOAD_REPEATS = 10
NUM_GUESSES = 3000
RANDOM_SEED = 42


class CoreBenchmarkBridge:
    def __init__(self, dll_path: str) -> None:
        self.lib = ctypes.CDLL(dll_path)

        self.lib.create_game.argtypes = [ctypes.c_int]
        self.lib.create_game.restype = ctypes.c_void_p

        self.lib.destroy_game.argtypes = [ctypes.c_void_p]
        self.lib.destroy_game.restype = None

        self.lib.start_new_game.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int
        ]
        self.lib.start_new_game.restype = ctypes.c_int

        self.lib.submit_guess.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)
        ]
        self.lib.submit_guess.restype = ctypes.c_int

        self.lib.get_target_word.argtypes = [ctypes.c_void_p]
        self.lib.get_target_word.restype = ctypes.c_wchar_p

        self.handle = self.lib.create_game(NUM_GUESSES + 100)

    def start_new_game(self, dict_path: str, length: int) -> bool:
        return bool(self.lib.start_new_game(self.handle, dict_path, length))

    def get_target_word(self) -> str:
        return self.lib.get_target_word(self.handle)

    def submit_guess_raw(self, guess: str, out_buf) -> int:
        return self.lib.submit_guess(self.handle, guess, out_buf)

    def close(self) -> None:
        if self.handle:
            self.lib.destroy_game(self.handle)
            self.handle = None


def load_dictionary_python(dict_path: str) -> tuple[list[str], set[str]]:
    with open(dict_path, "r", encoding="utf-8") as f:
        words_list = [line.strip() for line in f if line.strip()]
    return words_list, set(words_list)


def check_guess_python(guess: str, target: str, dictionary) -> list[int] | None:
    if guess not in dictionary:
        return None

    length = len(target)
    statuses = [0] * length
    remaining: dict[str, int] = {}

    for i in range(length):
        if guess[i] == target[i]:
            statuses[i] = 2
        else:
            ch = target[i]
            remaining[ch] = remaining.get(ch, 0) + 1

    for i in range(length):
        if statuses[i] == 2:
            continue
        ch = guess[i]
        if remaining.get(ch, 0) > 0:
            statuses[i] = 1
            remaining[ch] -= 1

    return statuses


def run_benchmarks() -> None:
    dll_path = os.path.abspath("WordleCore.dll")
    bridge = CoreBenchmarkBridge(dll_path)
    rng = random.Random(RANDOM_SEED)

    print("=== ЕКСПЕРИМЕНТ 1: Завантаження словника (середній час, мс) ===")
    print(f"{'Довжина':<10} {'Слів':<10} {'C++ DLL (мс)':<15} {'Python set (мс)':<15}")
    print("-" * 55)

    load_results = []
    guess_results = []

    for length in WORD_LENGTHS:
        dict_path = os.path.abspath(os.path.join("data", f"words_{length}.txt"))
        words_list, words_set = load_dictionary_python(dict_path)
        word_count = len(words_list)

        # Замір завантаження у C++ DLL
        t0 = time.perf_counter()
        for _ in range(LOAD_REPEATS):
            bridge.start_new_game(dict_path, length)
        cpp_load_ms = ((time.perf_counter() - t0) / LOAD_REPEATS) * 1000.0

        # Замір завантаження у Python
        t0 = time.perf_counter()
        for _ in range(LOAD_REPEATS):
            load_dictionary_python(dict_path)
        py_load_ms = ((time.perf_counter() - t0) / LOAD_REPEATS) * 1000.0

        load_results.append((length, word_count, cpp_load_ms, py_load_ms))
        print(f"{length:<10} {word_count:<10} {cpp_load_ms:<15.3f} {py_load_ms:<15.3f}")

        # Підготовка вибірки тестових слів (без загаданого, щоб гра не завершилась достроково)
        target = bridge.get_target_word()
        candidates = [w for w in words_list if w != target]
        sample_guesses = [rng.choice(candidates) for _ in range(NUM_GUESSES)]
        out_buf = (ctypes.c_int * length)()

        # 1. C++ DLL (ctypes + unordered_set)
        t0 = time.perf_counter()
        for guess in sample_guesses:
            bridge.submit_guess_raw(guess, out_buf)
        cpp_guess_ms = (time.perf_counter() - t0) * 1000.0

        # 2. Python set (хеш-таблиця)
        t0 = time.perf_counter()
        for guess in sample_guesses:
            check_guess_python(guess, target, words_set)
        py_set_ms = (time.perf_counter() - t0) * 1000.0

        # 3. Python list (лінійний пошук)
        t0 = time.perf_counter()
        for guess in sample_guesses:
            check_guess_python(guess, target, words_list)
        py_list_ms = (time.perf_counter() - t0) * 1000.0

        guess_results.append((length, word_count, cpp_guess_ms, py_set_ms, py_list_ms))

    print(f"\n=== ЕКСПЕРИМЕНТ 2: Обробка {NUM_GUESSES} спроб (загальний час, мс) ===")
    print(
        f"{'Довжина':<10} {'Слів':<10} {'C++ DLL (мс)':<15} "
        f"{'Py set (мс)':<15} {'Py list (мс)':<15}"
    )
    print("-" * 70)
    for length, word_count, cpp_ms, py_set_ms, py_list_ms in guess_results:
        print(
            f"{length:<10} {word_count:<10} {cpp_ms:<15.3f} "
            f"{py_set_ms:<15.3f} {py_list_ms:<15.3f}"
        )

    bridge.close()


if __name__ == "__main__":
    run_benchmarks()