#define WORDLECORE_EXPORTS
#include "WordleCore.h"

#include <windows.h>
#include <fstream>
#include <unordered_map>

namespace {
    std::wstring utf8ToWide(const std::string& str) {
        if (str.empty()) return {};
        int sizeNeeded = MultiByteToWideChar(
            CP_UTF8, 0, str.data(), static_cast<int>(str.size()), nullptr, 0
        );
        std::wstring result(sizeNeeded, L'\0');
        MultiByteToWideChar(
            CP_UTF8, 0, str.data(), static_cast<int>(str.size()), result.data(), sizeNeeded
        );
        return result;
    }
}

bool Dictionary::loadFromFile(const std::wstring& filePath) {
    wordList_.clear();
    wordSet_.clear();

    std::ifstream file(filePath, std::ios::binary);
    if (!file.is_open()) {
        return false;
    }

    std::string line;
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        if (line.empty()) continue;

        std::wstring wideWord = utf8ToWide(line);
        if (!wideWord.empty() && wordSet_.insert(wideWord).second) {
            wordList_.push_back(std::move(wideWord));
        }
    }
    return !wordList_.empty();
}

bool Dictionary::contains(const std::wstring& word) const {
    return wordSet_.find(word) != wordSet_.end();
}

std::wstring Dictionary::getRandomWord() {
    if (wordList_.empty()) return {};
    std::uniform_int_distribution<size_t> dist(0, wordList_.size() - 1);
    return wordList_[dist(rng_)];
}

size_t Dictionary::size() const {
    return wordList_.size();
}

WordleGame::WordleGame(int maxAttempts)
    : wordLength_(MIN_SUPPORTED_LENGTH),
    maxAttempts_(maxAttempts),
    attemptsUsed_(0),
    status_(GameStatus::Playing),
    pendingHintPos_(-1),
    pendingHintLetter_(L'\0') {
}

bool WordleGame::startNewGame(const std::wstring& dictPath, int wordLength) {
    if (wordLength < MIN_SUPPORTED_LENGTH || wordLength > MAX_SUPPORTED_LENGTH) {
        return false;
    }
    if (!dictionary_.loadFromFile(dictPath)) {
        return false;
    }

    wordLength_ = wordLength;
    targetWord_ = dictionary_.getRandomWord();
    attemptsUsed_ = 0;
    status_ = GameStatus::Playing;
    revealedPositions_.assign(wordLength_, false);
    pendingHintPos_ = -1;
    pendingHintLetter_ = L'\0';
    return true;
}

GuessError WordleGame::submitGuess(const std::wstring& guess, std::vector<int>& outStatuses) {
    if (status_ != GameStatus::Playing) {
        return GuessError::GameOver;
    }
    if (static_cast<int>(guess.size()) != wordLength_) {
        return GuessError::InvalidLength;
    }
    if (!dictionary_.contains(guess)) {
        return GuessError::NotInDictionary;
    }

    outStatuses.assign(wordLength_, static_cast<int>(LetterStatus::Absent));
    std::unordered_map<wchar_t, int> remainingCounts;

    // Перший прохід: точні збіги (зелені)
    int correctCount = 0;
    for (int i = 0; i < wordLength_; ++i) {
        if (guess[i] == targetWord_[i]) {
            outStatuses[i] = static_cast<int>(LetterStatus::Correct);
            revealedPositions_[i] = true;
            if (pendingHintPos_ == i) {
                pendingHintPos_ = -1;
                pendingHintLetter_ = L'\0';
            }
            ++correctCount;
        }
        else {
            remainingCounts[targetWord_[i]]++;
        }
    }

    // Другий прохід: літери не на своєму місці (жовті)
    for (int i = 0; i < wordLength_; ++i) {
        if (outStatuses[i] == static_cast<int>(LetterStatus::Correct)) {
            continue;
        }
        auto it = remainingCounts.find(guess[i]);
        if (it != remainingCounts.end() && it->second > 0) {
            outStatuses[i] = static_cast<int>(LetterStatus::Present);
            it->second--;
        }
    }

    ++attemptsUsed_;
    if (correctCount == wordLength_) {
        status_ = GameStatus::Won;
    }
    else if (attemptsUsed_ >= maxAttempts_) {
        status_ = GameStatus::Lost;
    }

    return GuessError::Ok;
}

HintData WordleGame::requestHint() {
    if (status_ != GameStatus::Playing) {
        return { L'\0', -1, 0 };
    }

    // Етап 2: якщо літеру вже підказали раніше — відкриваємо її точну позицію
    if (pendingHintPos_ != -1) {
        int pos = pendingHintPos_;
        wchar_t ch = pendingHintLetter_;
        revealedPositions_[pos] = true;
        pendingHintPos_ = -1;
        pendingHintLetter_ = L'\0';
        return { ch, pos, 2 };
    }

    // Етап 1: шукаємо ще не відкриту позицію і даємо лише літеру
    std::vector<int> hiddenIndices;
    for (int i = 0; i < wordLength_; ++i) {
        if (!revealedPositions_[i]) {
            hiddenIndices.push_back(i);
        }
    }

    if (hiddenIndices.empty()) {
        return { L'\0', -1, 0 };
    }

    std::mt19937 rng(std::random_device{}());
    std::uniform_int_distribution<size_t> dist(0, hiddenIndices.size() - 1);
    int chosenPos = hiddenIndices[dist(rng)];

    pendingHintPos_ = chosenPos;
    pendingHintLetter_ = targetWord_[chosenPos];

    return { pendingHintLetter_, -1, 1 };
}

// Реалізація C-API 
extern "C" {
    WORDLE_API void* create_game(int maxAttempts) {
        return new WordleGame(maxAttempts);
    }

    WORDLE_API void destroy_game(void* gamePtr) {
        delete static_cast<WordleGame*>(gamePtr);
    }

    WORDLE_API int start_new_game(void* gamePtr, const wchar_t* dictPath, int wordLength) {
        if (!gamePtr || !dictPath) return 0;
        return static_cast<WordleGame*>(gamePtr)->startNewGame(dictPath, wordLength) ? 1 : 0;
    }

    WORDLE_API int submit_guess(void* gamePtr, const wchar_t* guess, int* outStatuses) {
        if (!gamePtr || !guess || !outStatuses) return static_cast<int>(GuessError::InvalidLength);
        std::vector<int> statuses;
        GuessError err = static_cast<WordleGame*>(gamePtr)->submitGuess(guess, statuses);
        if (err == GuessError::Ok) {
            for (size_t i = 0; i < statuses.size(); ++i) {
                outStatuses[i] = statuses[i];
            }
        }
        return static_cast<int>(err);
    }

    WORDLE_API HintData request_hint(void* gamePtr) {
        if (!gamePtr) return { L'\0', -1, 0 };
        return static_cast<WordleGame*>(gamePtr)->requestHint();
    }

    WORDLE_API int get_game_status(void* gamePtr) {
        if (!gamePtr) return static_cast<int>(GameStatus::Lost);
        return static_cast<int>(static_cast<WordleGame*>(gamePtr)->getStatus());
    }

    WORDLE_API const wchar_t* get_target_word(void* gamePtr) {
        if (!gamePtr) return L"";
        return static_cast<WordleGame*>(gamePtr)->getTargetWord().c_str();
    }
}