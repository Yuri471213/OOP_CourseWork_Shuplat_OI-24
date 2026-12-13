#pragma once

#include <string>
#include <unordered_set>
#include <vector>
#include <random>

#ifdef WORDLECORE_EXPORTS
#define WORDLE_API __declspec(dllexport)
#else
#define WORDLE_API __declspec(dllimport)
#endif

constexpr int DEFAULT_MAX_ATTEMPTS = 6;
constexpr int MIN_SUPPORTED_LENGTH = 4;
constexpr int MAX_SUPPORTED_LENGTH = 7;

enum class LetterStatus : int {
    Absent = 0,   // Сіра: літери немає у слові
    Present = 1,  // Жовта: літера є, але не на своєму місці
    Correct = 2   // Зелена: літера на правильному місці
};

enum class GameStatus : int {
    Playing = 0,
    Won = 1,
    Lost = 2
};

enum class GuessError : int {
    Ok = 0,
    GameOver = 1,
    InvalidLength = 2,
    NotInDictionary = 3
};

struct HintData {
    wchar_t letter;
    int position;   // -1 на першому етапі, >= 0 на другому етапі
    int stage;      // 0 = підказок більше немає, 1 = лише літера, 2 = літера + позиція
};

class Dictionary {
public:
    bool loadFromFile(const std::wstring& filePath);
    bool contains(const std::wstring& word) const;
    std::wstring getRandomWord();
    size_t size() const;

private:
    std::vector<std::wstring> wordList_;
    std::unordered_set<std::wstring> wordSet_;
    std::mt19937 rng_{ std::random_device{}() };
};

class WordleGame {
public:
    explicit WordleGame(int maxAttempts = DEFAULT_MAX_ATTEMPTS);

    bool startNewGame(const std::wstring& dictPath, int wordLength);
    GuessError submitGuess(const std::wstring& guess, std::vector<int>& outStatuses);
    HintData requestHint();

    GameStatus getStatus() const { return status_; }
    const std::wstring& getTargetWord() const { return targetWord_; }
    int getAttemptsUsed() const { return attemptsUsed_; }
    int getMaxAttempts() const { return maxAttempts_; }

private:
    Dictionary dictionary_;
    std::wstring targetWord_;
    int wordLength_;
    int maxAttempts_;
    int attemptsUsed_;
    GameStatus status_;

    std::vector<bool> revealedPositions_;
    int pendingHintPos_;
    wchar_t pendingHintLetter_;
};

// Експортований C-інтерфейс для виклику з Python (ctypes)
extern "C" {
    WORDLE_API void* create_game(int maxAttempts);
    WORDLE_API void destroy_game(void* gamePtr);
    WORDLE_API int start_new_game(void* gamePtr, const wchar_t* dictPath, int wordLength);
    WORDLE_API int submit_guess(void* gamePtr, const wchar_t* guess, int* outStatuses);
    WORDLE_API HintData request_hint(void* gamePtr);
    WORDLE_API int get_game_status(void* gamePtr);
    WORDLE_API const wchar_t* get_target_word(void* gamePtr);
}