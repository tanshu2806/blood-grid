#include <cstdint>
#include <iomanip>
#include <iostream>

constexpr std::uint64_t GAMMA = 0x9E3779B97F4A7C15ULL;
constexpr std::uint64_t MIX1 = 0xBF58476D1CE4E5B9ULL;
constexpr std::uint64_t MIX2 = 0x94D049BB133111EBULL;

class SplitMix64 {
    std::uint64_t state;

public:
    explicit SplitMix64(std::uint64_t seed) : state(seed) {}

    std::uint64_t next() {
        state += GAMMA;
        std::uint64_t z = state;
        z = (z ^ (z >> 30)) * MIX1;
        z = (z ^ (z >> 27)) * MIX2;
        return z ^ (z >> 31);
    }
};

int main() {
    for (std::uint64_t seed : {0ULL, 42ULL}) {
        SplitMix64 rng(seed);
        std::cout << "\nSeed: " << seed << "\n";

        for (int i = 0; i < 5; ++i) {
            std::cout << "  [" << i << "] 0x"
                      << std::uppercase << std::hex
                      << std::setw(16) << std::setfill('0')
                      << rng.next() << "\n";
        }
    }
}
