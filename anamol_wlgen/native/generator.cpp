// ANAMOL Wordlist Generator — High-Speed Cross-Platform C++17 Engine
// Supports Windows (MinGW/MSVC), Linux, Kali, macOS, and Android (Termux).
//
// Protocol:
//   generator_bin --config <path>
//
// Config file format (UTF-8, line-based key=value, sections [words], [nums], [suffixes], [separators]):
//   mode=1|2|3|mask
//   output=<path or "-">
//   max_count=<int64, 0 for unlimited>
//   max_bytes=<int64, 0 for unlimited>
//   min_len=<int>
//   max_len=<int>
//   dedup=0|1
//   dedup_cap=<int64>
//   pad=0|1
//   depth=1|2|3
//   progress=0|1
//   mask=<pattern>           (when mode=mask)
//   cs1=<custom charset 1>   (for ?1 in mask)
//   cs2=<custom charset 2>   (for ?2 in mask)
//   [words]
//   ...
//   [nums]
//   ...
//   [suffixes]
//   ...
//   [separators]
//   ...
//
// Emits final JSON stats line on stderr when progress/stats enabled:
//   STATS:{"count":...,"bytes":...,"duplicates":...,"elapsed":...,"stopped":"done|max_count|max_bytes|signal"}

#include <algorithm>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_set>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

namespace {

std::atomic<bool> g_stop{false};

void handle_signal(int) {
    g_stop.store(true, std::memory_order_relaxed);
}

struct Config {
    std::string mode = "3";
    std::string output = "-";
    int64_t max_count = 0;      // 0 = generate all combinations
    int64_t max_bytes = 0;      // 0 = unlimited
    size_t min_len = 0;
    size_t max_len = 64;
    bool dedup = true;
    size_t dedup_cap = 2000000; // safe RAM cap (~120-180 MB worst case)
    bool pad = false;
    int depth = 2;
    bool progress = true;
    std::string mask;
    std::string cs1;
    std::string cs2;
    std::vector<std::string> words;
    std::vector<std::string> nums;
    std::vector<std::string> suffixes;
    std::vector<std::string> separators;
};

static inline std::string trim_cr(std::string s) {
    while (!s.empty() && (s.back() == '\r' || s.back() == '\n')) {
        s.pop_back();
    }
    return s;
}

bool parse_int64(const std::string& s, int64_t& out) {
    try {
        size_t pos = 0;
        long long v = std::stoll(s, &pos);
        if (pos != s.size()) return false;
        out = static_cast<int64_t>(v);
        return true;
    } catch (...) {
        return false;
    }
}

bool load_config(const std::string& path, Config& cfg, std::string& err) {
    std::ifstream in(path, std::ios::in | std::ios::binary);
    if (!in.is_open()) {
        err = "Cannot open config file: " + path;
        return false;
    }

    enum class Section { None, Words, Nums, Suffixes, Separators };
    Section sec = Section::None;
    std::string line;
    while (std::getline(in, line)) {
        line = trim_cr(line);
        if (line == "[words]") { sec = Section::Words; continue; }
        if (line == "[nums]") { sec = Section::Nums; continue; }
        if (line == "[suffixes]") { sec = Section::Suffixes; continue; }
        if (line == "[separators]") { sec = Section::Separators; continue; }

        if (sec == Section::Words) {
            if (!line.empty()) cfg.words.push_back(line);
            continue;
        }
        if (sec == Section::Nums) {
            if (!line.empty()) cfg.nums.push_back(line);
            continue;
        }
        if (sec == Section::Suffixes) {
            // Note: empty line means empty suffix ""! Preserve via literal marker <EMPTY>
            cfg.suffixes.push_back(line == "<EMPTY>" ? "" : line);
            continue;
        }
        if (sec == Section::Separators) {
            cfg.separators.push_back(line == "<EMPTY>" ? "" : line);
            continue;
        }

        auto eq = line.find('=');
        if (eq == std::string::npos) continue;
        std::string key = line.substr(0, eq);
        std::string val = line.substr(eq + 1);
        int64_t iv = 0;

        if (key == "mode") cfg.mode = val;
        else if (key == "output") cfg.output = val;
        else if (key == "max_count" && parse_int64(val, iv) && iv >= 0) cfg.max_count = iv;
        else if (key == "max_bytes" && parse_int64(val, iv) && iv >= 0) cfg.max_bytes = iv;
        else if (key == "min_len" && parse_int64(val, iv) && iv >= 0) cfg.min_len = static_cast<size_t>(iv);
        else if (key == "max_len" && parse_int64(val, iv) && iv >= 0) cfg.max_len = static_cast<size_t>(iv);
        else if (key == "dedup") cfg.dedup = (val != "0" && val != "false");
        else if (key == "dedup_cap" && parse_int64(val, iv) && iv >= 0) cfg.dedup_cap = static_cast<size_t>(iv);
        else if (key == "pad") cfg.pad = (val == "1" || val == "true");
        else if (key == "depth" && parse_int64(val, iv) && iv >= 1 && iv <= 3) cfg.depth = static_cast<int>(iv);
        else if (key == "progress") cfg.progress = (val != "0" && val != "false");
        else if (key == "mask") cfg.mask = val;
        else if (key == "cs1") cfg.cs1 = val;
        else if (key == "cs2") cfg.cs2 = val;
    }

    if (cfg.min_len > cfg.max_len) {
        err = "min_len (" + std::to_string(cfg.min_len) + ") cannot exceed max_len (" + std::to_string(cfg.max_len) + ")";
        return false;
    }
    if (cfg.suffixes.empty()) cfg.suffixes.push_back("");
    if (cfg.separators.empty()) cfg.separators.push_back("");
    return true;
}

std::string json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (char c : s) {
        if (c == '\\') out += "\\\\";
        else if (c == '"') out += "\\\"";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else out += c;
    }
    return out;
}

class Writer {
public:
    Writer(const Config& cfg)
        : cfg_(cfg),
          to_stdout_(cfg.output == "-"),
          buf_(1024 * 1024), // heap-allocated 1 MB buffer (safe on Android/Windows!)
          start_time_(std::chrono::steady_clock::now()),
          last_report_(start_time_) {
        if (cfg_.dedup && cfg_.dedup_cap > 0) {
            seen_.max_load_factor(0.75f);
        }
    }

    bool open(std::string& err) {
        if (to_stdout_) {
#ifdef _WIN32
            _setmode(_fileno(stdout), _O_BINARY);
#endif
            out_ = stdout;
            return true;
        }
        out_ = std::fopen(cfg_.output.c_str(), "wb");
        if (!out_) {
            err = "Cannot open output file: " + cfg_.output;
            return false;
        }
        std::setvbuf(out_, buf_.data(), _IOFBF, buf_.size());
        return true;
    }

    ~Writer() {
        flush_and_close();
    }

    void flush_and_close() {
        if (!out_) return;
        if (!pending_.empty()) {
            std::fwrite(pending_.data(), 1, pending_.size(), out_);
            pending_.clear();
        }
        std::fflush(out_);
        if (!to_stdout_) {
            std::fclose(out_);
        }
        out_ = nullptr;
    }

    bool stopped() const { return !stopped_reason_.empty(); }
    const std::string& stopped_reason() const { return stopped_reason_; }
    int64_t count() const { return count_; }
    int64_t bytes() const { return bytes_; }
    int64_t duplicates() const { return duplicates_; }
    bool dedup_capped() const { return dedup_capped_; }

    double elapsed_seconds() const {
        auto now = std::chrono::steady_clock::now();
        return std::chrono::duration<double>(now - start_time_).count();
    }

    // Returns false when generation must stop.
    bool emit(const std::string& pwd, bool check_len = true) {
        if (!stopped_reason_.empty()) return false;
        if (g_stop.load(std::memory_order_relaxed)) {
            stopped_reason_ = "signal";
            return false;
        }
        if (check_len && (pwd.size() < cfg_.min_len || pwd.size() > cfg_.max_len)) {
            return true;
        }
        if (cfg_.dedup) {
            if (seen_.size() < cfg_.dedup_cap) {
                auto [it, inserted] = seen_.insert(pwd);
                if (!inserted) {
                    duplicates_++;
                    return true;
                }
            } else {
                dedup_capped_ = true;
                if (seen_.find(pwd) != seen_.end()) {
                    duplicates_++;
                    return true;
                }
            }
        }
        const int64_t add_bytes = static_cast<int64_t>(pwd.size()) + 1;
        if (cfg_.max_bytes > 0 && (bytes_ + add_bytes) > cfg_.max_bytes) {
            stopped_reason_ = "max_bytes";
            return false;
        }

        pending_.append(pwd);
        pending_.push_back('\n');
        count_++;
        bytes_ += add_bytes;

        if (pending_.size() >= 262144) { // 256 KB write chunk
            if (std::fwrite(pending_.data(), 1, pending_.size(), out_) != pending_.size()) {
                stopped_reason_ = "write_error";
                return false;
            }
            pending_.clear();
            maybe_report();
        }

        if (cfg_.max_count > 0 && count_ >= cfg_.max_count) {
            stopped_reason_ = "max_count";
            return false;
        }
        return true;
    }

    void print_final_stats() const {
        double el = elapsed_seconds();
        if (el < 0.0001) el = 0.0001;
        std::string reason = stopped_reason_.empty() ? "done" : stopped_reason_;
        std::cerr << "\nSTATS:{\"count\":" << count_
                  << ",\"bytes\":" << bytes_
                  << ",\"duplicates\":" << duplicates_
                  << ",\"dedup_capped\":" << (dedup_capped_ ? "true" : "false")
                  << ",\"elapsed\":" << el
                  << ",\"stopped\":\"" << json_escape(reason) << "\"}\n";
    }

private:
    void maybe_report() {
        if (!cfg_.progress) return;
        auto now = std::chrono::steady_clock::now();
        double dt = std::chrono::duration<double>(now - last_report_).count();
        if (dt >= 0.4) {
            double el = std::chrono::duration<double>(now - start_time_).count();
            if (el < 0.001) el = 0.001;
            double rate = static_cast<double>(count_) / el;
            double mb = static_cast<double>(bytes_) / (1024.0 * 1024.0);
            std::cerr << "\rPROGRESS:" << count_ << ":" << mb << ":" << rate << std::flush;
            last_report_ = now;
        }
    }

    const Config& cfg_;
    bool to_stdout_;
    FILE* out_ = nullptr;
    std::vector<char> buf_;
    std::string pending_;
    std::unordered_set<std::string> seen_;
    bool dedup_capped_ = false;
    int64_t count_ = 0;
    int64_t bytes_ = 0;
    int64_t duplicates_ = 0;
    std::string stopped_reason_;
    std::chrono::steady_clock::time_point start_time_;
    std::chrono::steady_clock::time_point last_report_;
};

std::vector<std::string> build_pool(const Config& cfg) {
    std::vector<std::string> pool;
    std::unordered_set<std::string> seen;
    auto push_unique = [&](const std::string& s) {
        if (!s.empty() && seen.insert(s).second) {
            pool.push_back(s);
        }
    };
    if (cfg.mode == "1") {
        for (const auto& n : cfg.nums) push_unique(n);
    } else if (cfg.mode == "2") {
        for (const auto& w : cfg.words) push_unique(w);
    } else {
        for (const auto& w : cfg.words) push_unique(w);
        for (const auto& n : cfg.nums) push_unique(n);
    }
    return pool;
}

static inline std::string to_lower_ascii(std::string s) {
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return s;
}

bool run_wordlist(const Config& cfg, Writer& w) {
    std::vector<std::string> pool = build_pool(cfg);
    if (pool.empty()) {
        if (cfg.mode == "1") pool = {"1234", "5678", "0000", "786"};
        else pool = {"user", "admin", "password"};
    }

    // Precompute lowercase keys so e.g. "Rahim" and "rahim" don't repeat as "Rahimrahim"
    std::vector<std::string> pool_low;
    pool_low.reserve(pool.size());
    for (const auto& item : pool) pool_low.push_back(to_lower_ascii(item));

    std::string pwd;
    pwd.reserve(128);

    // Phase 1: Single item + suffix (highest probability)
    for (const auto& item : pool) {
        for (const auto& suf : cfg.suffixes) {
            pwd.assign(item).append(suf);
            if (!w.emit(pwd)) return true;
        }
    }

    if (cfg.depth < 2) goto pad_phase;

    // Phase 2: Two-item combinations (Item1 + Sep + Item2 + Suffix)
    for (size_t i = 0; i < pool.size(); i++) {
        for (size_t j = 0; j < pool.size(); j++) {
            if (i == j || pool_low[i] == pool_low[j]) continue;
            for (const auto& sep : cfg.separators) {
                std::string base;
                base.reserve(pool[i].size() + sep.size() + pool[j].size());
                base.assign(pool[i]).append(sep).append(pool[j]);
                if (base.size() > cfg.max_len) continue;
                for (const auto& suf : cfg.suffixes) {
                    pwd.assign(base).append(suf);
                    if (!w.emit(pwd)) return true;
                }
            }
        }
    }

    // Phase 3 (optional): Three-item combinations (limited to primary separators & suffix ""/"!"/"@123")
    if (cfg.depth >= 3) {
        std::vector<std::string> short_seps;
        for (const auto& s : cfg.separators) {
            if (s.empty() || s == "_" || s == "." || s == "-" || s == "@") short_seps.push_back(s);
        }
        if (short_seps.empty()) short_seps.push_back("");
        std::vector<std::string> short_sufs;
        for (const auto& s : cfg.suffixes) {
            if (s.empty() || s == "!" || s == "123" || s == "@123") short_sufs.push_back(s);
            if (short_sufs.size() >= 4) break;
        }
        if (short_sufs.empty()) short_sufs.push_back("");

        for (size_t i = 0; i < pool.size(); i++) {
            for (size_t j = 0; j < pool.size(); j++) {
                if (i == j || pool_low[i] == pool_low[j]) continue;
                for (size_t k = 0; k < pool.size(); k++) {
                    if (k == i || k == j || pool_low[k] == pool_low[i] || pool_low[k] == pool_low[j]) continue;
                    for (const auto& sep : short_seps) {
                        std::string base;
                        base.reserve(pool[i].size() + pool[j].size() + pool[k].size() + sep.size() * 2);
                        base.assign(pool[i]).append(sep).append(pool[j]).append(sep).append(pool[k]);
                        if (base.size() > cfg.max_len) continue;
                        for (const auto& suf : short_sufs) {
                            pwd.assign(base).append(suf);
                            if (!w.emit(pwd)) return true;
                        }
                    }
                }
            }
        }
    }

pad_phase:
    // Optional smart padding when user explicitly asked for --pad and max_count > 0
    if (cfg.pad && cfg.max_count > 0) {
        const std::string sep = (cfg.mode == "1") ? "" : "@";
        int64_t idx = 0;
        int64_t no_progress_streak = 0;
        const int64_t max_streak = static_cast<int64_t>(pool.size()) * 10000 + 1000;
        while (!w.stopped() && w.count() < cfg.max_count && no_progress_streak < max_streak) {
            const std::string& base = pool[static_cast<size_t>(idx) % pool.size()];
            std::string num_str = std::to_string(idx);
            idx++;
            pwd.assign(base).append(sep).append(num_str);
            if (pwd.size() < cfg.min_len || pwd.size() > cfg.max_len) {
                pwd.assign(base).append(num_str);
                if (pwd.size() < cfg.min_len || pwd.size() > cfg.max_len) {
                    no_progress_streak++;
                    continue;
                }
            }
            int64_t before = w.count();
            if (!w.emit(pwd, true)) return true;
            if (w.count() > before) no_progress_streak = 0;
            else no_progress_streak++;
        }
    }

    return true;
}

std::vector<std::string> parse_mask(const Config& cfg, std::string& err) {
    const std::string lower = "abcdefghijklmnopqrstuvwxyz";
    const std::string upper = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    const std::string digits = "0123456789";
    const std::string symbols = "!@#$%^&*()-_=+[]{}|;:,.<>?/~";
    const std::string hexl = "0123456789abcdef";
    const std::string hexu = "0123456789ABCDEF";
    const std::string all = lower + upper + digits + symbols;

    std::vector<std::string> slots;
    const std::string& m = cfg.mask;
    for (size_t i = 0; i < m.size(); i++) {
        if (m[i] == '?') {
            if (i + 1 >= m.size()) {
                err = "Trailing '?' in mask pattern";
                return {};
            }
            char code = m[++i];
            switch (code) {
                case 'l': slots.push_back(lower); break;
                case 'u': slots.push_back(upper); break;
                case 'd': slots.push_back(digits); break;
                case 's': slots.push_back(symbols); break;
                case 'a': slots.push_back(all); break;
                case 'h': slots.push_back(hexl); break;
                case 'H': slots.push_back(hexu); break;
                case '1':
                    if (cfg.cs1.empty()) { err = "Mask uses ?1 but custom charset 1 is empty"; return {}; }
                    slots.push_back(cfg.cs1);
                    break;
                case '2':
                    if (cfg.cs2.empty()) { err = "Mask uses ?2 but custom charset 2 is empty"; return {}; }
                    slots.push_back(cfg.cs2);
                    break;
                case '?': slots.push_back("?"); break;
                default:
                    err = std::string("Unknown mask placeholder: ?") + code;
                    return {};
            }
        } else {
            slots.emplace_back(1, m[i]);
        }
    }
    return slots;
}

bool run_mask(const Config& cfg, Writer& w, std::string& err) {
    if (cfg.mask.empty()) {
        err = "Empty mask pattern";
        return false;
    }
    auto slots = parse_mask(cfg, err);
    if (!err.empty()) return false;
    if (slots.empty()) {
        err = "Mask resolved to empty pattern";
        return false;
    }
    // Mask slots produce unique strings directly when charsets are deduplicated
    std::string current(slots.size(), '\0');
    std::vector<std::string> uniq_slots;
    uniq_slots.reserve(slots.size());
    for (const auto& s : slots) {
        std::string u;
        for (char c : s) {
            if (u.find(c) == std::string::npos) u.push_back(c);
        }
        uniq_slots.push_back(u);
    }

    // Iterative odometer to avoid deep recursion overhead
    std::vector<size_t> idx(uniq_slots.size(), 0);
    for (size_t i = 0; i < uniq_slots.size(); i++) current[i] = uniq_slots[i][0];

    while (true) {
        if (!w.emit(current, true)) break;
        int pos = static_cast<int>(uniq_slots.size()) - 1;
        while (pos >= 0) {
            idx[pos]++;
            if (idx[pos] < uniq_slots[pos].size()) {
                current[pos] = uniq_slots[pos][idx[pos]];
                break;
            }
            idx[pos] = 0;
            current[pos] = uniq_slots[pos][0];
            pos--;
        }
        if (pos < 0) break;
    }
    return true;
}

} // namespace

int main(int argc, char* argv[]) {
    std::signal(SIGINT, handle_signal);
#ifdef SIGTERM
    std::signal(SIGTERM, handle_signal);
#endif
#ifdef SIGPIPE
    std::signal(SIGPIPE, SIG_IGN);
#endif

    if (argc == 2 && std::string(argv[1]) == "--version") {
        std::cout << "anamol-wlgen-cpp 2.0.0\n";
        return 0;
    }
    if (argc != 3 || std::string(argv[1]) != "--config") {
        std::cerr << "Usage: " << (argc > 0 ? argv[0] : "generator_bin") << " --config <config_file>\n";
        return 2;
    }

    Config cfg;
    std::string err;
    if (!load_config(argv[2], cfg, err)) {
        std::cerr << "ERROR: " << err << "\n";
        return 1;
    }

    // Mask generator already produces unique outputs when charsets are deduped.
    // Disabling dedup for mask avoids wasting RAM on huge masks.
    if (cfg.mode == "mask") {
        cfg.dedup = false;
    }

    Writer writer(cfg);
    if (!writer.open(err)) {
        std::cerr << "ERROR: " << err << "\n";
        return 1;
    }

    bool ok = (cfg.mode == "mask") ? run_mask(cfg, writer, err) : run_wordlist(cfg, writer);
    writer.flush_and_close();
    writer.print_final_stats();
    if (!ok) {
        std::cerr << "ERROR: " << err << "\n";
        return 1;
    }
    return writer.stopped_reason() == "write_error" ? 1 : 0;
}
