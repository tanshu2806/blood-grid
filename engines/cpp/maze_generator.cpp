#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace algo_rush {

constexpr std::uint64_t MASK_53 = (1ULL << 53);
constexpr std::uint64_t GOLDEN_GAMMA = 0x9E3779B97F4A7C15ULL;
constexpr std::uint64_t MIX_1 = 0xBF58476D1CE4E5B9ULL;
constexpr std::uint64_t MIX_2 = 0x94D049BB133111EBULL;

class SplitMix64 {
private:
    std::uint64_t state;

public:
    explicit SplitMix64(std::uint64_t seed) : state(seed) {}

    std::uint64_t next_u64() {
        state += GOLDEN_GAMMA;

        std::uint64_t z = state;
        z = (z ^ (z >> 30)) * MIX_1;
        z = (z ^ (z >> 27)) * MIX_2;
        z ^= (z >> 31);

        return z;
    }
};

struct Maze {
    int width;
    int height;
    std::uint64_t seed;
    int start_x;
    int start_y;
    int goal_x;
    int goal_y;
    std::vector<std::string> grid;
};

std::uint64_t calculate_threshold(int density_bps) {
    // Equivalent to floor((2^53 * density_bps) / 10000),
    // without overflowing uint64_t.
    const std::uint64_t quotient = MASK_53 / 10000;
    const std::uint64_t remainder = MASK_53 % 10000;

    return quotient * static_cast<std::uint64_t>(density_bps)
         + (remainder * static_cast<std::uint64_t>(density_bps)) / 10000;
}

Maze generate_maze(
    int width,
    int height,
    std::uint64_t seed,
    int density_bps
) {
    if (width <= 0 || height <= 0) {
        throw std::invalid_argument("Dimensions must be positive.");
    }

    if (density_bps < 0 || density_bps > 10000) {
        throw std::invalid_argument("Density must be between 0 and 10000.");
    }

    if (static_cast<std::uint64_t>(width) *
        static_cast<std::uint64_t>(height) >
        static_cast<std::uint64_t>(std::numeric_limits<std::size_t>::max())) {
        throw std::invalid_argument("Grid is too large.");
    }

    Maze maze{
        width, height, seed,
        0, 0, width - 1, height - 1,
        {}
    };

    SplitMix64 rng(seed);
    const std::uint64_t threshold = calculate_threshold(density_bps);

    maze.grid.reserve(height);

    for (int y = 0; y < height; ++y) {
        std::string row;
        row.reserve(width);

        for (int x = 0; x < width; ++x) {
            const std::uint64_t random_value = rng.next_u64() >> 11;
            row.push_back(random_value < threshold ? '#' : '.');
        }

        maze.grid.push_back(row);
    }

    maze.grid[maze.start_y][maze.start_x] = '.';
    maze.grid[maze.goal_y][maze.goal_x] = '.';

    return maze;
}

void write_json(const Maze& maze, const std::string& output_path) {
    std::ofstream output(output_path);

    if (!output) {
        throw std::runtime_error("Could not open output file: " + output_path);
    }

    output << "{\n";
    output << "  \"generator\": \"splitmix64-v1\",\n";
    output << "  \"width\": " << maze.width << ",\n";
    output << "  \"height\": " << maze.height << ",\n";
    output << "  \"seed\": " << maze.seed << ",\n";
    output << "  \"grid\": [\n";

    for (std::size_t i = 0; i < maze.grid.size(); ++i) {
        output << "    \"" << maze.grid[i] << "\"";
        output << (i + 1 == maze.grid.size() ? "\n" : ",\n");
    }

    output << "  ],\n";
    output << "  \"start\": [0, 0],\n";
    output << "  \"goal\": [" << maze.goal_x << ", " << maze.goal_y << "]\n";
    output << "}\n";

    if (!output) {
        throw std::runtime_error("Failed while writing output file.");
    }
}

} // namespace algo_rush

int main(int argc, char* argv[]) {
    try {
        int width = 50;
        int height = 50;
        std::uint64_t seed = 42;
        int density_bps = 2800;
        std::string output_path;

        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];

            if (i + 1 >= argc) {
                throw std::invalid_argument("Missing value for " + arg);
            }

            const std::string value = argv[++i];

            if (arg == "--width") {
                width = std::stoi(value);
            } else if (arg == "--height") {
                height = std::stoi(value);
            } else if (arg == "--seed") {
                seed = std::stoull(value);
            } else if (arg == "--density-bps") {
                density_bps = std::stoi(value);
            } else if (arg == "--output") {
                output_path = value;
            } else {
                throw std::invalid_argument("Unknown argument: " + arg);
            }
        }

        if (output_path.empty()) {
            throw std::invalid_argument("--output is required.");
        }

        const auto maze = algo_rush::generate_maze(
            width, height, seed, density_bps
        );

        algo_rush::write_json(maze, output_path);

        std::cout << "Generated " << width << "x" << height << " maze\n";
        std::cout << "Seed: " << seed << "\n";
        std::cout << "Obstacle density: " << density_bps << " basis points\n";
        std::cout << "Output: " << output_path << "\n";

        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << "\n";
        return 1;
    }
}
