import os
import random
import urllib.request

DICTIONARY_URL = (
    "https://raw.githubusercontent.com/LibreOffice/dictionaries/"
    "master/uk_UA/uk_UA.dic"
)
UKRAINIAN_ALPHABET = set("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя")
MIN_WORD_LEN = 4
MAX_WORD_LEN = 7
OUTPUT_DIR = "data"


def is_valid_ukrainian_word(word: str) -> bool:
    # Перевірка islower() одразу відсіює власні назви (імена, міста тощо)
    return word.islower() and all(ch in UKRAINIAN_ALPHABET for ch in word)


def fetch_and_split_dictionaries() -> None:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"Завантаження українського словника (ВЕСУМ) з {DICTIONARY_URL} ...")

    buckets: dict[int, set[str]] = {
        length: set() for length in range(MIN_WORD_LEN, MAX_WORD_LEN + 1)
    }

    with urllib.request.urlopen(DICTIONARY_URL, timeout=20) as response:
        # Перший рядок у .dic файлі — це загальна кількість слів, пропускаємо його
        next(response, None)

        for raw_line in response:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line:
                continue

            # Відкидаємо граматичні прапорці після '/' (наприклад, "слово/123" -> "слово")
            word = line.split("/", 1)[0].strip()
            word_len = len(word)

            if MIN_WORD_LEN <= word_len <= MAX_WORD_LEN and is_valid_ukrainian_word(word):
                buckets[word_len].add(word)

    for length, words_set in buckets.items():
        words = sorted(words_set)
        filepath = os.path.join(OUTPUT_DIR, f"words_{length}.txt")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(words))
        print(f"Збережено {len(words)} слів -> {filepath}")


if __name__ == "__main__":
    fetch_and_split_dictionaries()