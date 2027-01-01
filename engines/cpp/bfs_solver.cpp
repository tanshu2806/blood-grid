#include <algorithm>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace blood_rush {

struct Maze {
    int width = 0;
    int height = 0;
    int sx = 0;
    int sy = 0;
    int gx = 0;
    int gy = 0;
    std::string grid; // flat row-major ASCII '.' / '#'
};

struct SolveResult {
    bool found = false;
    int path_length = 0;
};

struct BfsWorkspace {
    std::vector<std::uint32_t> visited;
    std::vector<int> parent;
    std::vector<int> queue;
    std::vector<int> path_buf;
    std::uint32_t stamp = 0;

    explicit BfsWorkspace(std::size_t max_cells)
        : visited(max_cells, 0), parent(max_cells, -1), queue(max_cells, 0) {
        path_buf.reserve(max_cells);
    }

    void ensure_capacity(std::size_t size) {
        if (visited.size() < size) {
            visited.assign(size, 0);
            parent.assign(size, -1);
            queue.resize(size);
            path_buf.reserve(size);
            stamp = 0;
        }
    }

    SolveResult solve(const Maze& m) {
        const int width = m.width;
        const int height = m.height;
        const std::size_t size = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
        ensure_capacity(size);

        const int start_idx = m.sy * width + m.sx;
        const int goal_idx = m.gy * width + m.gx;
        const char* grid = m.grid.data();

        if (grid[start_idx] == '#' || grid[goal_idx] == '#') {
            path_buf.clear();
            return {false, 0};
        }

        if (start_idx == goal_idx) {
            path_buf.clear();
            path_buf.push_back(start_idx);
            return {true, 0};
        }

        stamp += 1;
        if (stamp == 0x7FFFFFFFU) {
            std::fill(visited.begin(), visited.end(), 0U);
            stamp = 1;
        }
        const std::uint32_t s = stamp;

        std::size_t head = 0;
        std::size_t tail = 0;
        visited[start_idx] = s;
        parent[start_idx] = -1;
        queue[tail++] = start_idx;

        bool found = false;
        // Canonical 4-direction order: Right (+1,0), Down (0,+1), Left (-1,0), Up (0,-1)
        while (head < tail) {
            const int cur = queue[head++];
            if (cur == goal_idx) {
                found = true;
                break;
            }
            const int cx = cur % width;
            const int cy = cur / width;

            if (cx + 1 < width) {
                const int n = cur + 1;
                if (visited[n] != s && grid[n] == '.') {
                    visited[n] = s;
                    parent[n] = cur;
                    queue[tail++] = n;
                }
            }
            if (cy + 1 < height) {
                const int n = cur + width;
                if (visited[n] != s && grid[n] == '.') {
                    visited[n] = s;
                    parent[n] = cur;
                    queue[tail++] = n;
                }
            }
            if (cx > 0) {
                const int n = cur - 1;
                if (visited[n] != s && grid[n] == '.') {
                    visited[n] = s;
                    parent[n] = cur;
                    queue[tail++] = n;
                }
            }
            if (cy > 0) {
                const int n = cur - width;
                if (visited[n] != s && grid[n] == '.') {
                    visited[n] = s;
                    parent[n] = cur;
                    queue[tail++] = n;
                }
            }
        }

        path_buf.clear();
        if (!found) {
            return {false, 0};
        }

        int node = goal_idx;
        while (node != -1) {
            path_buf.push_back(node);
            node = parent[node];
        }
        std::reverse(path_buf.begin(), path_buf.end());
        return {true, static_cast<int>(path_buf.size()) - 1};
    }
};

// Minimal strict JSON parser for ENGINE_PROTOCOL_V1 input object (no external deps)
class JsonParser {
    const std::string& src;
    std::size_t pos = 0;

    void skip_ws() {
        while (pos < src.size() && (src[pos] == ' ' || src[pos] == '\t' || src[pos] == '\n' || src[pos] == '\r')) {
            ++pos;
        }
    }

    void expect(char c) {
        skip_ws();
        if (pos >= src.size() || src[pos] != c) {
            throw std::runtime_error(std::string("Expected '") + c + "' in JSON");
        }
        ++pos;
    }

public:
    explicit JsonParser(const std::string& s) : src(s) {}

    std::string parse_string() {
        skip_ws();
        expect('"');
        std::string out;
        while (pos < src.size() && src[pos] != '"') {
            if (src[pos] == '\\' && pos + 1 < src.size()) {
                ++pos;
                char esc = src[pos++];
                if (esc == '"' || esc == '\\' || esc == '/') out.push_back(esc);
                else if (esc == 'n') out.push_back('\n');
                else if (esc == 'r') out.push_back('\r');
                else if (esc == 't') out.push_back('\t');
                else out.push_back(esc);
            } else {
                out.push_back(src[pos++]);
            }
        }
        expect('"');
        return out;
    }

    std::int64_t parse_int() {
        skip_ws();
        bool neg = false;
        if (pos < src.size() && src[pos] == '-') {
            neg = true;
            ++pos;
        }
        std::int64_t val = 0;
        std::size_t start = pos;
        while (pos < src.size() && src[pos] >= '0' && src[pos] <= '9') {
            val = val * 10 + (src[pos++] - '0');
        }
        if (pos == start) throw std::runtime_error("Expected integer in JSON");
        return neg ? -val : val;
    }

    void skip_value() {
        skip_ws();
        if (pos >= src.size()) throw std::runtime_error("Unexpected EOF in JSON");
        char c = src[pos];
        if (c == '"') { (void)parse_string(); }
        else if (c == '[') {
            ++pos; skip_ws();
            if (pos < src.size() && src[pos] == ']') { ++pos; return; }
            while (true) {
                skip_value(); skip_ws();
                if (pos < src.size() && src[pos] == ',') { ++pos; continue; }
                expect(']'); break;
            }
        } else if (c == '{') {
            ++pos; skip_ws();
            if (pos < src.size() && src[pos] == '}') { ++pos; return; }
            while (true) {
                (void)parse_string(); expect(':'); skip_value(); skip_ws();
                if (pos < src.size() && src[pos] == ',') { ++pos; continue; }
                expect('}'); break;
            }
        } else {
            while (pos < src.size() && src[pos] != ',' && src[pos] != '}' && src[pos] != ']' &&
                   src[pos] != ' ' && src[pos] != '\n' && src[pos] != '\r' && src[pos] != '\t') {
                ++pos;
            }
        }
    }

    Maze parse_maze() {
        Maze m;
        bool has_start = false;
        bool has_goal = false;
        bool has_grid = false;
        std::vector<std::string> rows;
        expect('{');
        skip_ws();
        if (pos < src.size() && src[pos] == '}') {
            throw std::runtime_error("Empty maze JSON object");
        }
        while (true) {
            std::string key = parse_string();
            expect(':');
            if (key == "width") {
                m.width = static_cast<int>(parse_int());
            } else if (key == "height") {
                m.height = static_cast<int>(parse_int());
            } else if (key == "start") {
                expect('['); m.sx = static_cast<int>(parse_int()); expect(','); m.sy = static_cast<int>(parse_int()); expect(']');
                has_start = true;
            } else if (key == "goal") {
                expect('['); m.gx = static_cast<int>(parse_int()); expect(','); m.gy = static_cast<int>(parse_int()); expect(']');
                has_goal = true;
            } else if (key == "grid") {
                expect('['); skip_ws();
                if (pos < src.size() && src[pos] == ']') { ++pos; }
                else {
                    while (true) {
                        rows.push_back(parse_string());
                        skip_ws();
                        if (pos < src.size() && src[pos] == ',') { ++pos; continue; }
                        expect(']'); break;
                    }
                }
                has_grid = true;
            } else {
                skip_value();
            }
            skip_ws();
            if (pos < src.size() && src[pos] == ',') { ++pos; continue; }
            expect('}'); break;
        }
        if (m.width <= 0 || m.height <= 0) throw std::runtime_error("Invalid dimensions");
        if (!has_grid || !has_start || !has_goal) throw std::runtime_error("Missing required maze field");
        if (m.sx < 0 || m.sy < 0 || m.sx >= m.width || m.sy >= m.height) throw std::runtime_error("Start out of bounds");
        if (m.gx < 0 || m.gy < 0 || m.gx >= m.width || m.gy >= m.height) throw std::runtime_error("Goal out of bounds");
        if (static_cast<int>(rows.size()) != m.height) throw std::runtime_error("Row count mismatch");
        m.grid.reserve(static_cast<std::size_t>(m.width) * static_cast<std::size_t>(m.height));
        for (const auto& row : rows) {
            if (static_cast<int>(row.size()) != m.width) throw std::runtime_error("Row width mismatch");
            for (char ch : row) {
                if (ch != '.' && ch != '#') throw std::runtime_error("Invalid grid symbol");
            }
            m.grid.append(row);
        }
        return m;
    }
};

std::vector<Maze> load_rush_batch(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("Could not open batch file: " + path);
    std::size_t count = 0;
    in >> count;
    std::vector<Maze> mazes;
    mazes.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        Maze m;
        std::uint64_t seed = 0;
        in >> m.width >> m.height >> m.sx >> m.sy >> m.gx >> m.gy >> seed;
        in >> m.grid;
        if (m.grid.size() != static_cast<std::size_t>(m.width) * static_cast<std::size_t>(m.height)) {
            throw std::runtime_error("Grid size mismatch in batch file");
        }
        mazes.push_back(std::move(m));
    }
    return mazes;
}

} // namespace blood_rush

int main(int argc, char* argv[]) {
    try {
        std::string batch_path;
        std::string mode = "race";
        int warmup = 3;
        int reps = 15;
        int budget_ms = 200;

        for (int i = 1; i < argc; ++i) {
            std::string arg = argv[i];
            if (i + 1 >= argc) throw std::runtime_error("Missing value for " + arg);
            std::string val = argv[++i];
            if (arg == "--batch") batch_path = val;
            else if (arg == "--mode") mode = val;
            else if (arg == "--warmup") warmup = std::stoi(val);
            else if (arg == "--reps") reps = std::stoi(val);
            else if (arg == "--budget-ms") budget_ms = std::stoi(val);
            else throw std::runtime_error("Unknown argument: " + arg);
        }

        if (batch_path.empty()) {
            std::ostringstream buf;
            buf << std::cin.rdbuf();
            const std::string input = buf.str();
            blood_rush::JsonParser parser(input);
            blood_rush::Maze m = parser.parse_maze();
            blood_rush::BfsWorkspace ws(static_cast<std::size_t>(m.width) * static_cast<std::size_t>(m.height));
            const auto res = ws.solve(m);
            std::cout << "{\"found\":" << (res.found ? "true" : "false") << ",\"path\":[";
            if (res.found) {
                for (std::size_t i = 0; i < ws.path_buf.size(); ++i) {
                    if (i > 0) std::cout << ',';
                    const int idx = ws.path_buf[i];
                    std::cout << '[' << (idx % m.width) << ',' << (idx / m.width) << ']';
                }
            }
            std::cout << "],\"path_length\":" << res.path_length << "}\n";
            return 0;
        }

        const auto mazes = blood_rush::load_rush_batch(batch_path);
        std::size_t max_cells = 0;
        for (const auto& m : mazes) {
            max_cells = std::max(max_cells, static_cast<std::size_t>(m.width) * static_cast<std::size_t>(m.height));
        }
        blood_rush::BfsWorkspace ws(max_cells);
        using Clock = std::chrono::steady_clock;

        if (mode == "race") {
            volatile std::uint64_t sink = 0;
            for (int w = 0; w < warmup; ++w) {
                for (const auto& m : mazes) {
                    const auto r = ws.solve(m);
                    sink += static_cast<std::uint64_t>(r.path_length);
                }
            }
            std::vector<std::int64_t> rep_ns;
            rep_ns.reserve(static_cast<std::size_t>(reps));
            std::uint64_t found_count = 0;
            std::uint64_t checksum = 0;

            for (int r = 0; r < reps; ++r) {
                std::uint64_t fc = 0;
                std::uint64_t cs = 0;
                const auto t0 = Clock::now();
                for (const auto& m : mazes) {
                    const auto res = ws.solve(m);
                    if (res.found) {
                        fc += 1;
                        cs += static_cast<std::uint64_t>(res.path_length);
                    }
                }
                const auto t1 = Clock::now();
                rep_ns.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
                found_count = fc;
                checksum = cs;
            }
            sink += checksum;

            std::int64_t total_ns = 0;
            for (auto ns : rep_ns) total_ns += ns;
            auto sorted = rep_ns;
            std::sort(sorted.begin(), sorted.end());
            const std::size_t mid = sorted.size() / 2;
            const std::int64_t median_ns = (sorted.size() % 2 == 1)
                ? sorted[mid]
                : (sorted[mid - 1] + sorted[mid]) / 2;
            const double mean_ns = static_cast<double>(total_ns) / static_cast<double>(reps);
            const std::uint64_t completed = static_cast<std::uint64_t>(mazes.size()) * static_cast<std::uint64_t>(reps);
            const double throughput = total_ns > 0 ? (static_cast<double>(completed) / (static_cast<double>(total_ns) / 1e9)) : 0.0;

            std::cout << "{\"engine\":\"cpp\",\"mode\":\"race\",\"mazes_per_rep\":" << mazes.size()
                      << ",\"warmup\":" << warmup << ",\"reps\":" << reps << ",\"rep_ns\":[";
            for (std::size_t i = 0; i < rep_ns.size(); ++i) {
                if (i > 0) std::cout << ',';
                std::cout << rep_ns[i];
            }
            std::cout << "],\"total_ns\":" << total_ns
                      << ",\"mean_ns\":" << static_cast<std::int64_t>(mean_ns + 0.5)
                      << ",\"median_ns\":" << median_ns
                      << ",\"completed_mazes\":" << completed
                      << ",\"throughput_mazes_per_sec\":" << std::fixed << std::setprecision(2) << throughput
                      << ",\"found_count_per_rep\":" << found_count
                      << ",\"path_length_sum_per_rep\":" << checksum << "}\n";
            return 0;
        }

        if (mode == "blink") {
            volatile std::uint64_t sink = 0;
            for (int w = 0; w < warmup; ++w) {
                for (const auto& m : mazes) {
                    const auto r = ws.solve(m);
                    sink += static_cast<std::uint64_t>(r.path_length);
                }
            }
            const std::int64_t budget_ns = static_cast<std::int64_t>(budget_ms) * 1000000LL;
            std::uint64_t completed = 0;
            std::uint64_t found_total = 0;
            std::uint64_t checksum = 0;
            std::size_t idx = 0;
            std::int64_t elapsed_ns = 0;
            const auto t0 = Clock::now();
            while (true) {
                const auto res = ws.solve(mazes[idx]);
                if (res.found) {
                    found_total += 1;
                    checksum += static_cast<std::uint64_t>(res.path_length);
                }
                completed += 1;
                if (++idx == mazes.size()) idx = 0;
                elapsed_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count();
                if (elapsed_ns >= budget_ns) break;
            }
            sink += checksum;
            const double throughput = elapsed_ns > 0 ? (static_cast<double>(completed) / (static_cast<double>(elapsed_ns) / 1e9)) : 0.0;
            std::cout << "{\"engine\":\"cpp\",\"mode\":\"blink\",\"budget_ms\":" << budget_ms
                      << ",\"completed_mazes\":" << completed
                      << ",\"elapsed_ns\":" << elapsed_ns
                      << ",\"throughput_mazes_per_sec\":" << std::fixed << std::setprecision(2) << throughput
                      << ",\"found_total\":" << found_total
                      << ",\"path_length_sum\":" << checksum << "}\n";
            return 0;
        }

        throw std::runtime_error("Unknown mode: " + mode);
    } catch (const std::exception& e) {
        std::cerr << "Error: " << e.what() << "\n";
        return 1;
    }
}
