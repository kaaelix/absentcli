// Headless C++20 + Skia renderer for AbsentMotion XML.

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#define AMX_POPEN _popen
#define AMX_POPEN_READ "rb"
#define AMX_PCLOSE _pclose
#else
#define AMX_POPEN popen
#define AMX_POPEN_READ "r"
#define AMX_PCLOSE pclose
#endif

#include "effects.h"
#include "scene.h"

#include "include/core/SkCanvas.h"
#include "include/core/SkColorSpace.h"
#include "include/core/SkData.h"
#include "include/core/SkImage.h"
#include "include/core/SkImageInfo.h"
#include "include/core/SkPaint.h"
#include "include/core/SkPixmap.h"
#include "include/core/SkStream.h"
#include "include/core/SkSurface.h"
#include "include/encode/SkPngEncoder.h"

namespace fs = std::filesystem;

namespace {

struct Args {
    std::string mode = "still";
    std::string effectsPath;
    std::vector<std::string> extraEffects;
    std::string scenePath;
    std::string mediaDir;
    std::string outPath;
    std::string outDir;
    std::string timesFile;
    int width = 0;
    int height = 0;
    double fps = 30.0;
    double timeMs = 0.0;
    double fromMs = 0.0;
    double toMs = -1.0;
    double stepMs = 0.0;
    uint32_t bgColor = 0xFF000000;
    bool fastBlur = false;
    bool quiet = false;
};

void PrintUsage() {
    std::fprintf(stderr,
        "amx_render: Headless Skia CLI renderer for AbsentMotion XML\n"
        "Usage:\n"
        "  amx_render --mode still --effects effects.txt --scene scene.xml --time-ms 4000 --out frame.png [options]\n"
        "  amx_render --mode frames --effects effects.txt --scene scene.xml --from-ms 0 --to-ms 3000 --step-ms 166.7 --out-dir ./frames\n"
        "  amx_render --mode times --effects effects.txt --scene scene.xml --times-file dirty.txt --out-dir ./frames\n"
        "  amx_render --mode raw-stream --effects effects.txt --scene scene.xml --fps 30 [--from-ms 0 --to-ms 15000]\n"
        "Options:\n"
        "  --extra-effects <file>  Additional runtime effects.txt (repeatable, e.g. from .abmfx packs)\n"
        "  --media-dir <dir>       Directory for images, video frame folders (<stem>_frames/), and 3D .obj meshes\n"
        "  --width <W>             Override output width (default: scene.width)\n"
        "  --height <H>            Override output height (default: scene.height)\n"
        "  --bg <AARRGGBB>         Hex background clear color (default: FF000000; 00000000 for alpha)\n"
        "  --fast-blur             Enable faster shutter/blur approximation for previews\n"
        "  --quiet                 Suppress stderr progress logs\n");
}

bool ParseHexColor(const std::string& hex, uint32_t* out) {
    std::string s = hex;
    if (!s.empty() && s[0] == '#') s = s.substr(1);
    if (s.size() == 6) s = "FF" + s;
    if (s.size() != 8) return false;
    char* end = nullptr;
    unsigned long v = std::strtoul(s.c_str(), &end, 16);
    if (!end || *end != '\0') return false;
    *out = static_cast<uint32_t>(v);
    return true;
}

bool ParseArgs(int argc, char** argv, Args* a) {
    for (int i = 1; i < argc; i++) {
        std::string k = argv[i];
        auto need = [&](const char* flag) -> const char* {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "Missing value for %s\n", flag);
                return nullptr;
            }
            return argv[++i];
        };
        if (k == "--help" || k == "-h") {
            PrintUsage();
            return false;
        } else if (k == "--mode") {
            const char* v = need("--mode"); if (!v) return false; a->mode = v;
        } else if (k == "--effects") {
            const char* v = need("--effects"); if (!v) return false; a->effectsPath = v;
        } else if (k == "--extra-effects") {
            const char* v = need("--extra-effects"); if (!v) return false; a->extraEffects.emplace_back(v);
        } else if (k == "--scene") {
            const char* v = need("--scene"); if (!v) return false; a->scenePath = v;
        } else if (k == "--media-dir") {
            const char* v = need("--media-dir"); if (!v) return false; a->mediaDir = v;
        } else if (k == "--out") {
            const char* v = need("--out"); if (!v) return false; a->outPath = v;
        } else if (k == "--out-dir") {
            const char* v = need("--out-dir"); if (!v) return false; a->outDir = v;
        } else if (k == "--times-file") {
            const char* v = need("--times-file"); if (!v) return false; a->timesFile = v;
        } else if (k == "--width") {
            const char* v = need("--width"); if (!v) return false; a->width = std::atoi(v);
        } else if (k == "--height") {
            const char* v = need("--height"); if (!v) return false; a->height = std::atoi(v);
        } else if (k == "--fps") {
            const char* v = need("--fps"); if (!v) return false; a->fps = std::strtod(v, nullptr);
        } else if (k == "--time-ms") {
            const char* v = need("--time-ms"); if (!v) return false; a->timeMs = std::strtod(v, nullptr);
        } else if (k == "--from-ms") {
            const char* v = need("--from-ms"); if (!v) return false; a->fromMs = std::strtod(v, nullptr);
        } else if (k == "--to-ms") {
            const char* v = need("--to-ms"); if (!v) return false; a->toMs = std::strtod(v, nullptr);
        } else if (k == "--step-ms") {
            const char* v = need("--step-ms"); if (!v) return false; a->stepMs = std::strtod(v, nullptr);
        } else if (k == "--bg") {
            const char* v = need("--bg"); if (!v) return false;
            if (!ParseHexColor(v, &a->bgColor)) {
                std::fprintf(stderr, "Invalid --bg hex color: %s\n", v);
                return false;
            }
        } else if (k == "--fast-blur") {
            a->fastBlur = true;
        } else if (k == "--quiet") {
            a->quiet = true;
        } else {
            std::fprintf(stderr, "Unknown argument: %s\n", k.c_str());
            return false;
        }
    }
    if (a->effectsPath.empty() || a->scenePath.empty()) {
        std::fprintf(stderr, "Error: --effects and --scene are required.\n");
        PrintUsage();
        return false;
    }
    return true;
}

std::string ReadFile(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return {};
    std::ostringstream ss;
    ss << in.rdbuf();
    return ss.str();
}

std::string StripScheme(const std::string& uri) {
    auto pos = uri.find("://");
    if (pos != std::string::npos) return uri.substr(pos + 3);
    if (uri.rfind("amproj:", 0) == 0) return uri.substr(7);
    if (uri.rfind("skin:", 0) == 0) return uri.substr(5);
    auto sep = uri.find('\x1e');
    if (sep != std::string::npos) return uri.substr(0, sep);
    return uri;
}

std::string BaseNameOf(const std::string& p) {
    auto pos = p.find_last_of("/\\");
    return pos == std::string::npos ? p : p.substr(pos + 1);
}

std::string ToLowerAscii(std::string s) {
    for (char& c : s) {
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    }
    return s;
}

fs::path ResolveAssetPath(const std::string& rawUri, const std::string& mediaDir, const std::string& sceneDir) {
    std::string cleaned = StripScheme(rawUri);
    std::vector<fs::path> candidates;
    candidates.emplace_back(cleaned);
    if (!mediaDir.empty()) {
        candidates.emplace_back(fs::path(mediaDir) / cleaned);
        candidates.emplace_back(fs::path(mediaDir) / BaseNameOf(cleaned));
    }
    if (!sceneDir.empty()) {
        candidates.emplace_back(fs::path(sceneDir) / cleaned);
        candidates.emplace_back(fs::path(sceneDir) / BaseNameOf(cleaned));
    }
    std::error_code ec;
    for (const auto& c : candidates) {
        if (fs::is_regular_file(c, ec)) return c;
    }
    return {};
}

// Built-in lightweight Wavefront .obj (+ .mtl textures) loader -> am::Model for <model src="...obj"/>
struct LoadedModel {
    std::shared_ptr<am::Model> model;
    std::unordered_map<int, std::vector<uint8_t>> embeddedTextures;
    std::unordered_map<int, fs::path> textureFiles;
};

LoadedModel LoadObjModel(const fs::path& objPath) {
    LoadedModel res;
    std::ifstream in(objPath);
    if (!in) return res;
    std::vector<float> vpos, vnorm, vuv;
    auto model = std::make_shared<am::Model>();
    model->twoSided = true;

    std::unordered_map<std::string, int> mtlSlot;
    std::unordered_map<std::string, fs::path> mtlTex;
    int curSlot = 0;

    auto loadMtl = [&](const std::string& mtlName) {
        fs::path mp = objPath.parent_path() / mtlName;
        std::ifstream mf(mp);
        if (!mf) return;
        std::string ln, active;
        while (std::getline(mf, ln)) {
            if (ln.empty() || ln[0] == '#') continue;
            std::istringstream ms(ln);
            std::string h;
            ms >> h;
            if (h == "newmtl") {
                ms >> active;
            } else if (h == "map_Kd" && !active.empty()) {
                std::string tex;
                std::getline(ms, tex);
                auto first = tex.find_first_not_of(" \t\r\n");
                auto last = tex.find_last_not_of(" \t\r\n");
                if (first != std::string::npos) {
                    tex = tex.substr(first, last - first + 1);
                    mtlTex[active] = mp.parent_path() / tex;
                }
            }
        }
    };

    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ss(line);
        std::string head;
        ss >> head;
        if (head == "mtllib") {
            std::string name;
            std::getline(ss, name);
            auto first = name.find_first_not_of(" \t\r\n");
            auto last = name.find_last_not_of(" \t\r\n");
            if (first != std::string::npos) loadMtl(name.substr(first, last - first + 1));
        } else if (head == "usemtl") {
            std::string name;
            ss >> name;
            auto it = mtlSlot.find(name);
            if (it == mtlSlot.end()) {
                int slot = static_cast<int>(mtlSlot.size());
                mtlSlot[name] = slot;
                auto tit = mtlTex.find(name);
                if (tit != mtlTex.end()) res.textureFiles[slot] = tit->second;
                curSlot = slot;
            } else {
                curSlot = it->second;
            }
        } else if (head == "v") {
            float x = 0, y = 0, z = 0;
            ss >> x >> y >> z;
            vpos.insert(vpos.end(), {x, y, z});
        } else if (head == "vn") {
            float x = 0, y = 1, z = 0;
            ss >> x >> y >> z;
            vnorm.insert(vnorm.end(), {x, y, z});
        } else if (head == "vt") {
            float u = 0, v = 0;
            ss >> u >> v;
            vuv.insert(vuv.end(), {u, 1.0f - v});
        } else if (head == "f") {
            std::vector<int> faceIdx;
            std::string tok;
            while (ss >> tok) {
                int vi = 0, ti = 0, ni = 0;
                if (std::sscanf(tok.c_str(), "%d/%d/%d", &vi, &ti, &ni) == 3) {
                } else if (std::sscanf(tok.c_str(), "%d//%d", &vi, &ni) == 2) {
                } else if (std::sscanf(tok.c_str(), "%d/%d", &vi, &ti) == 2) {
                } else {
                    std::sscanf(tok.c_str(), "%d", &vi);
                }
                int nv = static_cast<int>(vpos.size() / 3);
                if (vi < 0) vi = nv + 1 + vi;
                if (vi <= 0 || vi > nv) continue;
                int outIdx = static_cast<int>(model->positions.size() / 3);
                model->positions.insert(model->positions.end(),
                    {vpos[(vi - 1) * 3], vpos[(vi - 1) * 3 + 1], vpos[(vi - 1) * 3 + 2]});

                int nn = static_cast<int>(vnorm.size() / 3);
                if (ni < 0) ni = nn + 1 + ni;
                if (ni > 0 && ni <= nn) {
                    model->normals.insert(model->normals.end(),
                        {vnorm[(ni - 1) * 3], vnorm[(ni - 1) * 3 + 1], vnorm[(ni - 1) * 3 + 2]});
                } else {
                    model->normals.insert(model->normals.end(), {0.0f, 0.0f, 1.0f});
                }

                int nt = static_cast<int>(vuv.size() / 2);
                if (ti < 0) ti = nt + 1 + ti;
                if (ti > 0 && ti <= nt) {
                    model->uvs.insert(model->uvs.end(), {vuv[(ti - 1) * 2], vuv[(ti - 1) * 2 + 1]});
                } else {
                    model->uvs.insert(model->uvs.end(), {0.0f, 0.0f});
                }
                model->colors.push_back(0xFFFFFFFFu);
                faceIdx.push_back(outIdx);
            }
            for (size_t k = 1; k + 1 < faceIdx.size(); k++) {
                model->triangles.insert(model->triangles.end(), {faceIdx[0], faceIdx[k], faceIdx[k + 1]});
                model->slots.push_back(curSlot);
            }
        }
    }
    if (model->triangles.empty()) return res;

    // Normalize mesh to unit cube centered at origin
    float minX = std::numeric_limits<float>::max(), minY = minX, minZ = minX;
    float maxX = -minX, maxY = -minX, maxZ = -minX;
    for (size_t i = 0; i + 2 < model->positions.size(); i += 3) {
        minX = std::min(minX, model->positions[i]);     maxX = std::max(maxX, model->positions[i]);
        minY = std::min(minY, model->positions[i + 1]); maxY = std::max(maxY, model->positions[i + 1]);
        minZ = std::min(minZ, model->positions[i + 2]); maxZ = std::max(maxZ, model->positions[i + 2]);
    }
    float cx = 0.5f * (minX + maxX), cy = 0.5f * (minY + maxY), cz = 0.5f * (minZ + maxZ);
    float span = std::max({maxX - minX, maxY - minY, maxZ - minZ, 1e-4f});
    for (size_t i = 0; i + 2 < model->positions.size(); i += 3) {
        model->positions[i]     = (model->positions[i] - cx) / span;
        model->positions[i + 1] = (model->positions[i + 1] - cy) / span;
        model->positions[i + 2] = (model->positions[i + 2] - cz) / span;
    }
    res.model = std::move(model);
    return res;
}

// Built-in lightweight glTF 2.0 binary (.glb) mesh + embedded textures + skeletal skinning loader -> am::Model + am::SetModelParts
namespace glb_detail {
struct Accessor { int bufferView = -1; int byteOffset = 0; int componentType = 0; int count = 0; };
struct BufferView { int byteOffset = 0; int byteLength = 0; int byteStride = 0; };

int ExtractInt(const std::string& obj, const std::string& key, int def = -1) {
    std::string pat = "\"" + key + "\"";
    auto p = obj.find(pat);
    if (p == std::string::npos) return def;
    p = obj.find(':', p + pat.size());
    if (p == std::string::npos) return def;
    p++;
    while (p < obj.size() && (obj[p] == ' ' || obj[p] == '\t' || obj[p] == '\n' || obj[p] == '\r')) p++;
    return std::atoi(obj.c_str() + p);
}

std::string ExtractString(const std::string& obj, const std::string& key) {
    std::string pat = "\"" + key + "\"";
    auto p = obj.find(pat);
    if (p == std::string::npos) return {};
    p = obj.find(':', p + pat.size());
    if (p == std::string::npos) return {};
    p = obj.find('"', p + 1);
    if (p == std::string::npos) return {};
    auto end = obj.find('"', p + 1);
    if (end == std::string::npos) return {};
    return obj.substr(p + 1, end - p - 1);
}

std::string ExtractSubObject(const std::string& obj, const std::string& key) {
    std::string pat = "\"" + key + "\"";
    auto p = obj.find(pat);
    if (p == std::string::npos) return {};
    p = obj.find('{', p + pat.size());
    if (p == std::string::npos) return {};
    int depth = 0;
    bool inStr = false;
    for (size_t i = p; i < obj.size(); i++) {
        char c = obj[i];
        if (c == '"' && (i == 0 || obj[i - 1] != '\\')) inStr = !inStr;
        if (inStr) continue;
        if (c == '{') depth++;
        else if (c == '}') {
            depth--;
            if (depth == 0) return obj.substr(p, i - p + 1);
        }
    }
    return {};
}

std::vector<int> ExtractIntArray(const std::string& obj, const std::string& key) {
    std::vector<int> out;
    std::string pat = "\"" + key + "\"";
    auto p = obj.find(pat);
    if (p == std::string::npos) return out;
    p = obj.find('[', p + pat.size());
    if (p == std::string::npos) return out;
    auto end = obj.find(']', p + 1);
    if (end == std::string::npos) return out;
    const char* cur = obj.c_str() + p + 1;
    const char* stop = obj.c_str() + end;
    while (cur < stop) {
        while (cur < stop && (*cur == ' ' || *cur == ',' || *cur == '\t' || *cur == '\n' || *cur == '\r')) cur++;
        if (cur >= stop) break;
        char* next = nullptr;
        long v = std::strtol(cur, &next, 10);
        if (next == cur) break;
        out.push_back(static_cast<int>(v));
        cur = next;
    }
    return out;
}

std::vector<float> ExtractFloatArray(const std::string& obj, const std::string& key) {
    std::vector<float> out;
    std::string pat = "\"" + key + "\"";
    auto p = obj.find(pat);
    if (p == std::string::npos) return out;
    p = obj.find('[', p + pat.size());
    if (p == std::string::npos) return out;
    auto end = obj.find(']', p + 1);
    if (end == std::string::npos) return out;
    const char* cur = obj.c_str() + p + 1;
    const char* stop = obj.c_str() + end;
    while (cur < stop) {
        while (cur < stop && (*cur == ' ' || *cur == ',' || *cur == '\t' || *cur == '\n' || *cur == '\r')) cur++;
        if (cur >= stop) break;
        char* next = nullptr;
        float v = std::strtof(cur, &next);
        if (next == cur) break;
        out.push_back(v);
        cur = next;
    }
    return out;
}

std::array<float, 16> NodeLocalColMajor(const std::string& nodeObj) {
    std::array<float, 16> m = {
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        0, 0, 0, 1
    };
    auto mat = ExtractFloatArray(nodeObj, "matrix");
    if (mat.size() == 16) {
        for (size_t i = 0; i < 16; i++) m[i] = mat[i];
        return m;
    }
    float tx = 0, ty = 0, tz = 0;
    auto tr = ExtractFloatArray(nodeObj, "translation");
    if (tr.size() >= 3) { tx = tr[0]; ty = tr[1]; tz = tr[2]; }

    float qx = 0, qy = 0, qz = 0, qw = 1;
    auto rot = ExtractFloatArray(nodeObj, "rotation");
    if (rot.size() >= 4) {
        float len = std::sqrt(rot[0] * rot[0] + rot[1] * rot[1] + rot[2] * rot[2] + rot[3] * rot[3]);
        if (len > 1e-6f) { qx = rot[0] / len; qy = rot[1] / len; qz = rot[2] / len; qw = rot[3] / len; }
    }

    float sx = 1, sy = 1, sz = 1;
    auto sc = ExtractFloatArray(nodeObj, "scale");
    if (sc.size() >= 3) { sx = sc[0]; sy = sc[1]; sz = sc[2]; }

    float xx = qx * qx, yy = qy * qy, zz = qz * qz;
    float xy = qx * qy, xz = qx * qz, yz = qy * qz;
    float wx = qw * qx, wy = qw * qy, wz = qw * qz;

    // Column-major T * R * S
    m[0] = (1.0f - 2.0f * (yy + zz)) * sx;
    m[1] = (2.0f * (xy + wz)) * sx;
    m[2] = (2.0f * (xz - wy)) * sx;
    m[3] = 0.0f;

    m[4] = (2.0f * (xy - wz)) * sy;
    m[5] = (1.0f - 2.0f * (xx + zz)) * sy;
    m[6] = (2.0f * (yz + wx)) * sy;
    m[7] = 0.0f;

    m[8]  = (2.0f * (xz + wy)) * sz;
    m[9]  = (2.0f * (yz - wx)) * sz;
    m[10] = (1.0f - 2.0f * (xx + yy)) * sz;
    m[11] = 0.0f;

    m[12] = tx;
    m[13] = ty;
    m[14] = tz;
    m[15] = 1.0f;
    return m;
}

std::vector<std::string> SplitJsonArrayObjects(const std::string& json, const std::string& arrayKey) {
    std::vector<std::string> out;
    std::string pat = "\"" + arrayKey + "\"";
    auto p = json.find(pat);
    if (p == std::string::npos) return out;
    p = json.find('[', p + pat.size());
    if (p == std::string::npos) return out;
    int depth = 0, objDepth = 0;
    size_t objStart = std::string::npos;
    bool inStr = false;
    for (size_t i = p; i < json.size(); i++) {
        char c = json[i];
        if (c == '"' && (i == 0 || json[i - 1] != '\\')) inStr = !inStr;
        if (inStr) continue;
        if (c == '[') depth++;
        else if (c == ']') { depth--; if (depth == 0) break; }
        else if (depth == 1 && c == '{') { if (objDepth == 0) objStart = i; objDepth++; }
        else if (depth == 1 && c == '}') {
            objDepth--;
            if (objDepth == 0 && objStart != std::string::npos) {
                out.push_back(json.substr(objStart, i - objStart + 1));
                objStart = std::string::npos;
            }
        }
    }
    return out;
}
}  // namespace glb_detail

LoadedModel LoadGlbModel(const fs::path& glbPath) {
    LoadedModel res;
    std::string raw = ReadFile(glbPath.string());
    if (raw.size() < 20) return res;
    auto u32 = [&](size_t off) -> uint32_t {
        uint32_t v = 0;
        std::memcpy(&v, raw.data() + off, 4);
        return v;
    };
    if (u32(0) != 0x46546C67u || u32(4) != 2u) return res;  // "glTF" v2

    std::string jsonChunk;
    const uint8_t* binPtr = nullptr;
    size_t binSize = 0;
    size_t pos = 12;
    while (pos + 8 <= raw.size()) {
        uint32_t len = u32(pos);
        uint32_t type = u32(pos + 4);
        pos += 8;
        if (pos + len > raw.size()) break;
        if (type == 0x4E4F534Au) jsonChunk.assign(raw.data() + pos, len);       // JSON
        else if (type == 0x004E4942u) { binPtr = reinterpret_cast<const uint8_t*>(raw.data() + pos); binSize = len; }  // BIN
        pos += len;
    }
    if (jsonChunk.empty() || !binPtr) return res;

    std::vector<glb_detail::Accessor> accs;
    for (const auto& s : glb_detail::SplitJsonArrayObjects(jsonChunk, "accessors")) {
        accs.push_back({
            glb_detail::ExtractInt(s, "bufferView", -1),
            glb_detail::ExtractInt(s, "byteOffset", 0),
            glb_detail::ExtractInt(s, "componentType", 0),
            glb_detail::ExtractInt(s, "count", 0),
        });
    }
    std::vector<glb_detail::BufferView> bvs;
    for (const auto& s : glb_detail::SplitJsonArrayObjects(jsonChunk, "bufferViews")) {
        bvs.push_back({
            glb_detail::ExtractInt(s, "byteOffset", 0),
            glb_detail::ExtractInt(s, "byteLength", 0),
            glb_detail::ExtractInt(s, "byteStride", 0),
        });
    }

    auto readFloats = [&](int accIdx, int comps, std::vector<float>* dst) -> bool {
        if (accIdx < 0 || accIdx >= (int)accs.size()) return false;
        const auto& a = accs[accIdx];
        if (a.bufferView < 0 || a.bufferView >= (int)bvs.size() || a.componentType != 5126) return false;
        const auto& bv = bvs[a.bufferView];
        size_t stride = bv.byteStride > 0 ? (size_t)bv.byteStride : (size_t)(comps * 4);
        size_t base = (size_t)bv.byteOffset + (size_t)a.byteOffset;
        if (base + (size_t)a.count * stride > binSize) return false;
        for (int i = 0; i < a.count; i++) {
            const uint8_t* p = binPtr + base + (size_t)i * stride;
            for (int c = 0; c < comps; c++) {
                float f = 0;
                std::memcpy(&f, p + c * 4, 4);
                dst->push_back(f);
            }
        }
        return true;
    };

    auto readJoints4 = [&](int accIdx, std::vector<int>* dst) -> bool {
        if (accIdx < 0 || accIdx >= (int)accs.size()) return false;
        const auto& a = accs[accIdx];
        if (a.bufferView < 0 || a.bufferView >= (int)bvs.size()) return false;
        const auto& bv = bvs[a.bufferView];
        size_t base = (size_t)bv.byteOffset + (size_t)a.byteOffset;
        if (a.componentType == 5121) {  // UNSIGNED_BYTE
            size_t stride = bv.byteStride > 0 ? (size_t)bv.byteStride : 4;
            if (base + (size_t)a.count * stride > binSize) return false;
            for (int i = 0; i < a.count; i++) {
                const uint8_t* p = binPtr + base + (size_t)i * stride;
                for (int c = 0; c < 4; c++) dst->push_back((int)p[c]);
            }
            return true;
        }
        if (a.componentType == 5123) {  // UNSIGNED_SHORT
            size_t stride = bv.byteStride > 0 ? (size_t)bv.byteStride : 8;
            if (base + (size_t)a.count * stride > binSize) return false;
            for (int i = 0; i < a.count; i++) {
                const uint8_t* p = binPtr + base + (size_t)i * stride;
                for (int c = 0; c < 4; c++) {
                    uint16_t v = 0;
                    std::memcpy(&v, p + c * 2, 2);
                    dst->push_back((int)v);
                }
            }
            return true;
        }
        return false;
    };

    auto readWeights4 = [&](int accIdx, std::vector<float>* dst) -> bool {
        if (accIdx < 0 || accIdx >= (int)accs.size()) return false;
        const auto& a = accs[accIdx];
        if (a.bufferView < 0 || a.bufferView >= (int)bvs.size()) return false;
        const auto& bv = bvs[a.bufferView];
        size_t base = (size_t)bv.byteOffset + (size_t)a.byteOffset;
        if (a.componentType == 5126) return readFloats(accIdx, 4, dst);
        if (a.componentType == 5121) {
            size_t stride = bv.byteStride > 0 ? (size_t)bv.byteStride : 4;
            if (base + (size_t)a.count * stride > binSize) return false;
            for (int i = 0; i < a.count; i++) {
                const uint8_t* p = binPtr + base + (size_t)i * stride;
                for (int c = 0; c < 4; c++) dst->push_back(p[c] / 255.0f);
            }
            return true;
        }
        if (a.componentType == 5123) {
            size_t stride = bv.byteStride > 0 ? (size_t)bv.byteStride : 8;
            if (base + (size_t)a.count * stride > binSize) return false;
            for (int i = 0; i < a.count; i++) {
                const uint8_t* p = binPtr + base + (size_t)i * stride;
                for (int c = 0; c < 4; c++) {
                    uint16_t v = 0;
                    std::memcpy(&v, p + c * 2, 2);
                    dst->push_back(v / 65535.0f);
                }
            }
            return true;
        }
        return false;
    };

    auto model = std::make_shared<am::Model>();
    model->twoSided = true;
    std::vector<int> vJoints;
    std::vector<float> vWeights;
    bool hasSkinAttribs = false;

    for (const auto& meshObj : glb_detail::SplitJsonArrayObjects(jsonChunk, "meshes")) {
        for (const auto& prim : glb_detail::SplitJsonArrayObjects(meshObj, "primitives")) {
            int posAcc = glb_detail::ExtractInt(prim, "POSITION", -1);
            int normAcc = glb_detail::ExtractInt(prim, "NORMAL", -1);
            int uvAcc = glb_detail::ExtractInt(prim, "TEXCOORD_0", -1);
            int jntAcc = glb_detail::ExtractInt(prim, "JOINTS_0", -1);
            int wgtAcc = glb_detail::ExtractInt(prim, "WEIGHTS_0", -1);
            int idxAcc = glb_detail::ExtractInt(prim, "indices", -1);
            int matIdx = glb_detail::ExtractInt(prim, "material", 0);
            if (matIdx < 0) matIdx = 0;
            int baseVert = static_cast<int>(model->positions.size() / 3);
            std::vector<float> pTmp, nTmp, uTmp, wTmp;
            std::vector<int> jTmp;
            if (!readFloats(posAcc, 3, &pTmp) || pTmp.empty()) continue;
            int nVerts = static_cast<int>(pTmp.size() / 3);
            model->positions.insert(model->positions.end(), pTmp.begin(), pTmp.end());
            if (readFloats(normAcc, 3, &nTmp) && (int)nTmp.size() == nVerts * 3) {
                model->normals.insert(model->normals.end(), nTmp.begin(), nTmp.end());
            } else {
                for (int i = 0; i < nVerts; i++) model->normals.insert(model->normals.end(), {0.0f, 0.0f, 1.0f});
            }
            if (readFloats(uvAcc, 2, &uTmp) && (int)uTmp.size() == nVerts * 2) {
                model->uvs.insert(model->uvs.end(), uTmp.begin(), uTmp.end());
            } else {
                for (int i = 0; i < nVerts; i++) model->uvs.insert(model->uvs.end(), {0.0f, 0.0f});
            }
            if (readJoints4(jntAcc, &jTmp) && readWeights4(wgtAcc, &wTmp) &&
                (int)jTmp.size() == nVerts * 4 && (int)wTmp.size() == nVerts * 4) {
                vJoints.insert(vJoints.end(), jTmp.begin(), jTmp.end());
                vWeights.insert(vWeights.end(), wTmp.begin(), wTmp.end());
                hasSkinAttribs = true;
            } else {
                for (int i = 0; i < nVerts * 4; i++) {
                    vJoints.push_back(-1);
                    vWeights.push_back(0.0f);
                }
            }
            for (int i = 0; i < nVerts; i++) model->colors.push_back(0xFFFFFFFFu);

            if (idxAcc >= 0 && idxAcc < (int)accs.size()) {
                const auto& a = accs[idxAcc];
                if (a.bufferView >= 0 && a.bufferView < (int)bvs.size()) {
                    const auto& bv = bvs[a.bufferView];
                    size_t base = (size_t)bv.byteOffset + (size_t)a.byteOffset;
                    if (a.componentType == 5123 && base + (size_t)a.count * 2 <= binSize) {
                        for (int i = 0; i + 2 < a.count; i += 3) {
                            uint16_t i0, i1, i2;
                            std::memcpy(&i0, binPtr + base + i * 2, 2);
                            std::memcpy(&i1, binPtr + base + (i + 1) * 2, 2);
                            std::memcpy(&i2, binPtr + base + (i + 2) * 2, 2);
                            model->triangles.insert(model->triangles.end(), {baseVert + i0, baseVert + i1, baseVert + i2});
                            model->slots.push_back(matIdx);
                        }
                    } else if (a.componentType == 5125 && base + (size_t)a.count * 4 <= binSize) {
                        for (int i = 0; i + 2 < a.count; i += 3) {
                            uint32_t i0, i1, i2;
                            std::memcpy(&i0, binPtr + base + i * 4, 4);
                            std::memcpy(&i1, binPtr + base + (i + 1) * 4, 4);
                            std::memcpy(&i2, binPtr + base + (i + 2) * 4, 4);
                            model->triangles.insert(model->triangles.end(), {baseVert + (int)i0, baseVert + (int)i1, baseVert + (int)i2});
                            model->slots.push_back(matIdx);
                        }
                    }
                }
            } else {
                for (int i = 0; i + 2 < nVerts; i += 3) {
                    model->triangles.insert(model->triangles.end(), {baseVert + i, baseVert + i + 1, baseVert + i + 2});
                    model->slots.push_back(matIdx);
                }
            }
        }
    }
    if (model->triangles.empty()) return res;

    // Preserve raw bind-pose vertices/normals before normalizing to unit cube
    std::vector<float> rawBindPos = model->positions;
    std::vector<float> rawBindNorm = model->normals;

    float minX = std::numeric_limits<float>::max(), minY = minX, minZ = minX;
    float maxX = -minX, maxY = -minX, maxZ = -minX;
    for (size_t i = 0; i + 2 < model->positions.size(); i += 3) {
        minX = std::min(minX, model->positions[i]);     maxX = std::max(maxX, model->positions[i]);
        minY = std::min(minY, model->positions[i + 1]); maxY = std::max(maxY, model->positions[i + 1]);
        minZ = std::min(minZ, model->positions[i + 2]); maxZ = std::max(maxZ, model->positions[i + 2]);
    }
    float cx = 0.5f * (minX + maxX), cy = 0.5f * (minY + maxY), cz = 0.5f * (minZ + maxZ);
    float span = std::max({maxX - minX, maxY - minY, maxZ - minZ, 1e-4f});
    float invSpan = 1.0f / span;
    for (size_t i = 0; i + 2 < model->positions.size(); i += 3) {
        model->positions[i]     = (model->positions[i] - cx) * invSpan;
        model->positions[i + 1] = (model->positions[i + 1] - cy) * invSpan;
        model->positions[i + 2] = (model->positions[i + 2] - cz) * invSpan;
    }

    // Attach skeletal skin (am::ModelSkin) via am::SetModelParts when GLB contains skins + nodes
    auto nodeObjs = glb_detail::SplitJsonArrayObjects(jsonChunk, "nodes");
    auto skinObjs = glb_detail::SplitJsonArrayObjects(jsonChunk, "skins");
    if (hasSkinAttribs && !nodeObjs.empty() && !skinObjs.empty()) {
        const size_t nNodes = nodeObjs.size();
        std::vector<int> rawParent(nNodes, -1);
        std::vector<std::vector<int>> children(nNodes);
        for (size_t i = 0; i < nNodes; i++) {
            for (int ch : glb_detail::ExtractIntArray(nodeObjs[i], "children")) {
                if (ch >= 0 && (size_t)ch < nNodes && rawParent[(size_t)ch] == -1) {
                    rawParent[(size_t)ch] = (int)i;
                    children[i].push_back(ch);
                }
            }
        }
        // Topological order so parents[b] < b (required by am::SetModelParts)
        std::vector<int> topoOrder;
        topoOrder.reserve(nNodes);
        std::vector<uint8_t> visited(nNodes, 0);
        auto visit = [&](auto&& self, size_t u) -> void {
            if (visited[u]) return;
            visited[u] = 1;
            topoOrder.push_back((int)u);
            for (int ch : children[u]) self(self, (size_t)ch);
        };
        for (size_t i = 0; i < nNodes; i++) {
            if (rawParent[i] == -1) visit(visit, i);
        }
        for (size_t i = 0; i < nNodes; i++) {
            if (!visited[i]) visit(visit, i);
        }

        const size_t bCount = topoOrder.size();
        std::vector<int> nodeToBone(nNodes, -1);
        for (size_t b = 0; b < bCount; b++) nodeToBone[(size_t)topoOrder[b]] = (int)b;

        std::vector<int> parents(bCount, -1);
        std::vector<int> ids(bCount, 0);
        std::vector<float> locals;
        locals.reserve(bCount * 16);
        for (size_t b = 0; b < bCount; b++) {
            int nIdx = topoOrder[b];
            ids[b] = nIdx;
            int rp = rawParent[(size_t)nIdx];
            if (rp >= 0 && nodeToBone[(size_t)rp] >= 0 && nodeToBone[(size_t)rp] < (int)b) {
                parents[b] = nodeToBone[(size_t)rp];
            }
            auto loc = glb_detail::NodeLocalColMajor(nodeObjs[(size_t)nIdx]);
            locals.insert(locals.end(), loc.begin(), loc.end());
        }

        auto jointNodes = glb_detail::ExtractIntArray(skinObjs[0], "joints");
        const size_t jCount = jointNodes.size();
        const size_t vCount = model->positions.size() / 3;
        if (jCount > 0 && jCount <= 65536 && bCount > 0 && bCount <= 65536 && vJoints.size() == vCount * 4) {
            std::vector<int> jointBones(jCount, 0);
            bool validJoints = true;
            for (size_t j = 0; j < jCount; j++) {
                int jn = jointNodes[j];
                if (jn < 0 || (size_t)jn >= nNodes || nodeToBone[(size_t)jn] < 0) {
                    validJoints = false;
                    break;
                }
                jointBones[j] = nodeToBone[(size_t)jn];
            }
            if (validJoints) {
                std::vector<float> invBinds;
                int ibmAcc = glb_detail::ExtractInt(skinObjs[0], "inverseBindMatrices", -1);
                if (!readFloats(ibmAcc, 16, &invBinds) || invBinds.size() != jCount * 16) {
                    invBinds.assign(jCount * 16, 0.0f);
                    for (size_t j = 0; j < jCount; j++) {
                        invBinds[j * 16 + 0] = invBinds[j * 16 + 5] = invBinds[j * 16 + 10] = invBinds[j * 16 + 15] = 1.0f;
                    }
                }
                for (size_t i = 0; i < vJoints.size(); i++) {
                    if (vJoints[i] < 0 || vJoints[i] >= (int)jCount) {
                        vJoints[i] = -1;
                        vWeights[i] = 0.0f;
                    }
                }

                std::vector<int> skinInts;
                skinInts.reserve(3 + 2 * bCount + jCount + 4 * vCount);
                skinInts.push_back((int)bCount);
                skinInts.push_back((int)jCount);
                skinInts.push_back((int)vCount);
                skinInts.insert(skinInts.end(), parents.begin(), parents.end());
                skinInts.insert(skinInts.end(), ids.begin(), ids.end());
                skinInts.insert(skinInts.end(), jointBones.begin(), jointBones.end());
                skinInts.insert(skinInts.end(), vJoints.begin(), vJoints.end());

                float normMat[16] = {
                    invSpan, 0, 0, 0,
                    0, invSpan, 0, 0,
                    0, 0, invSpan, 0,
                    -cx * invSpan, -cy * invSpan, -cz * invSpan, 1.0f
                };
                std::vector<float> skinFloats;
                skinFloats.reserve(16 + 16 * bCount + 16 * jCount + 10 * vCount);
                skinFloats.insert(skinFloats.end(), normMat, normMat + 16);
                skinFloats.insert(skinFloats.end(), locals.begin(), locals.end());
                skinFloats.insert(skinFloats.end(), invBinds.begin(), invBinds.end());
                skinFloats.insert(skinFloats.end(), rawBindPos.begin(), rawBindPos.end());
                skinFloats.insert(skinFloats.end(), rawBindNorm.begin(), rawBindNorm.end());
                skinFloats.insert(skinFloats.end(), vWeights.begin(), vWeights.end());

                am::SetModelParts(model.get(), {}, std::move(skinInts), std::move(skinFloats));
            }
        }
    }

    // Extract embedded PNG/JPG textures from glTF materials -> textures -> images (bufferView or uri)
    auto matObjs = glb_detail::SplitJsonArrayObjects(jsonChunk, "materials");
    auto texObjs = glb_detail::SplitJsonArrayObjects(jsonChunk, "textures");
    auto imgObjs = glb_detail::SplitJsonArrayObjects(jsonChunk, "images");
    for (size_t mi = 0; mi < matObjs.size(); mi++) {
        std::string bct = glb_detail::ExtractSubObject(matObjs[mi], "baseColorTexture");
        if (bct.empty()) continue;
        int texIdx = glb_detail::ExtractInt(bct, "index", -1);
        if (texIdx < 0 || (size_t)texIdx >= texObjs.size()) continue;
        int imgIdx = glb_detail::ExtractInt(texObjs[(size_t)texIdx], "source", -1);
        if (imgIdx < 0 || (size_t)imgIdx >= imgObjs.size()) continue;
        const std::string& imgObj = imgObjs[(size_t)imgIdx];
        int bvIdx = glb_detail::ExtractInt(imgObj, "bufferView", -1);
        if (bvIdx >= 0 && (size_t)bvIdx < bvs.size()) {
            const auto& bv = bvs[(size_t)bvIdx];
            if (bv.byteOffset >= 0 && bv.byteLength > 0 &&
                (size_t)bv.byteOffset + (size_t)bv.byteLength <= binSize) {
                const uint8_t* ptr = binPtr + bv.byteOffset;
                res.embeddedTextures[(int)mi].assign(ptr, ptr + bv.byteLength);
            }
        } else {
            std::string imgUri = glb_detail::ExtractString(imgObj, "uri");
            if (!imgUri.empty() && imgUri.rfind("data:", 0) != 0) {
                res.textureFiles[(int)mi] = glbPath.parent_path() / imgUri;
            }
        }
    }

    res.model = std::move(model);
    return res;
}

struct XmlVideoAttrs {
    int inTimeMs = 0;
    int outTimeMs = 0;
    double speed = 1.0;
    bool loop = false;
};

void CollectXmlVideoAttrs(const am::XmlNode& node, std::unordered_map<int64_t, XmlVideoAttrs>* out) {
    if (const char* idStr = node.attr("id")) {
        int64_t id = std::strtoll(idStr, nullptr, 10);
        if (id != 0) {
            XmlVideoAttrs va;
            if (const char* s = node.attr("inTime")) va.inTimeMs = std::max(0, std::atoi(s));
            if (const char* s = node.attr("outTime")) va.outTimeMs = std::max(0, std::atoi(s));
            if (const char* s = node.attr("speed")) {
                double sp = std::strtod(s, nullptr);
                if (sp > 0.01 && std::isfinite(sp)) va.speed = sp;
            }
            if (const char* s = node.attr("loop")) va.loop = (std::strcmp(s, "true") == 0);
            if (va.inTimeMs > 0 || va.outTimeMs > 0 || std::fabs(va.speed - 1.0) > 1e-4 || va.loop) {
                (*out)[id] = va;
            }
        }
    }
    for (const auto& ch : node.children) {
        if (ch) CollectXmlVideoAttrs(*ch, out);
    }
}

struct VideoLayerTiming {
    int absStartMs = 0;
    int endMs = 0;
    int inTimeMs = 0;
    int outTimeMs = 0;
    double speed = 1.0;
    bool loop = false;
    const am::Layer* parentGroup = nullptr;
};

sk_sp<SkImage> DecodeRasterBytes(const uint8_t* data, size_t size) {
    if (!data || size == 0) return nullptr;
    sk_sp<SkData> skd = SkData::MakeWithCopy(data, size);
    if (!skd) return nullptr;
    sk_sp<SkImage> img = SkImages::DeferredFromEncodedData(skd);
    if (img) {
        if (auto r = img->makeRasterImage(nullptr)) img = r;
    }
    return img;
}

sk_sp<SkImage> DecodeRasterFile(const fs::path& fp) {
    if (fp.empty()) return nullptr;
    std::string pathStr = fp.string();
    sk_sp<SkData> skd = SkData::MakeFromFileName(pathStr.c_str());
    if (!skd) return nullptr;
    sk_sp<SkImage> img = SkImages::DeferredFromEncodedData(skd);
    if (img) {
        if (auto r = img->makeRasterImage(nullptr)) img = r;
    }
    return img;
}

void NormalizeParsedLayers(std::vector<am::Layer>& layers) {
    for (auto& l : layers) {
        if (l.kind == "text" && l.fillType.empty()) {
            l.fillType = "color";
        }
        if (l.children) {
            NormalizeParsedLayers(*l.children);
        }
    }
}

void IndexLayersAndModels(
    const std::vector<am::Layer>& layers,
    int parentOffsetMs,
    const am::Layer* parentGroup,
    const std::unordered_map<int64_t, XmlVideoAttrs>& xmlVideoAttrs,
    std::unordered_map<int64_t, VideoLayerTiming>* timingMap,
    std::unordered_map<std::string, sk_sp<SkImage>>* preloadedImages,
    const std::string& mediaDir,
    const std::string& sceneDir,
    bool quiet) {
    for (const auto& l : layers) {
        int absStart = parentOffsetMs + l.startTime;
        VideoLayerTiming vt;
        vt.absStartMs = absStart;
        vt.endMs = parentOffsetMs + l.endTime;
        vt.parentGroup = parentGroup;
        if (auto it = xmlVideoAttrs.find(l.id); it != xmlVideoAttrs.end()) {
            vt.inTimeMs = it->second.inTimeMs;
            vt.outTimeMs = it->second.outTimeMs;
            vt.speed = it->second.speed;
            vt.loop = it->second.loop;
        }
        (*timingMap)[l.id] = vt;

        if (l.kind == "model" && !l.mediaUri.empty()) {
            fs::path mp = ResolveAssetPath(l.mediaUri, mediaDir, sceneDir);
            if (!mp.empty()) {
                LoadedModel loaded;
                std::string ext = ToLowerAscii(mp.extension().string());
                if (ext == ".obj") loaded = LoadObjModel(mp);
                else if (ext == ".glb") loaded = LoadGlbModel(mp);
                if (loaded.model) {
                    am::SetModel(l.mediaUri, loaded.model);
                    int texLoaded = 0;
                    for (const auto& [slot, bytes] : loaded.embeddedTextures) {
                        if (auto img = DecodeRasterBytes(bytes.data(), bytes.size())) {
                            (*preloadedImages)[l.mediaUri + "#" + std::to_string(slot)] = img;
                            texLoaded++;
                        }
                    }
                    for (const auto& [slot, fp] : loaded.textureFiles) {
                        std::string key = l.mediaUri + "#" + std::to_string(slot);
                        if (preloadedImages->count(key)) continue;
                        fs::path resolved = fs::is_regular_file(fp) ? fp : ResolveAssetPath(fp.string(), mediaDir, sceneDir);
                        if (auto img = DecodeRasterFile(resolved)) {
                            (*preloadedImages)[key] = img;
                            texLoaded++;
                        }
                    }
                    // Also handle XML <material index="k" picture="file"/> overrides encoded after '\x1e'
                    auto sep = l.mediaUri.find('\x1e');
                    if (sep != std::string::npos) {
                        std::string looks = l.mediaUri.substr(sep + 1);
                        size_t start = 0;
                        while (start < looks.size()) {
                            auto nxt = looks.find('\x1d', start);
                            std::string item = looks.substr(start, nxt == std::string::npos ? std::string::npos : nxt - start);
                            auto mid = item.find('\x1f');
                            if (mid != std::string::npos) {
                                std::string slotStr = item.substr(0, mid);
                                std::string picUri = item.substr(mid + 1);
                                fs::path picPath = ResolveAssetPath(picUri, mediaDir, sceneDir);
                                if (auto img = DecodeRasterFile(picPath)) {
                                    (*preloadedImages)[l.mediaUri + "#" + slotStr] = img;
                                    texLoaded++;
                                }
                            }
                            if (nxt == std::string::npos) break;
                            start = nxt + 1;
                        }
                    }
                    if (!quiet) {
                        std::string fname = mp.filename().string();
                        std::fprintf(stderr, "[amx_render] Loaded 3D %s model '%s' (%zu tris, %d tex%s)\n",
                                     ext.c_str(), fname.c_str(), loaded.model->triangles.size() / 3,
                                     texLoaded, loaded.model->skin ? ", skinned" : "");
                    }
                }
            }
        }
        if (l.children) {
            IndexLayersAndModels(*l.children, absStart, l.kind == "embedScene" ? &l : parentGroup,
                                 xmlVideoAttrs, timingMap, preloadedImages, mediaDir, sceneDir, quiet);
        }
    }
}

class MediaResolver {
public:
    MediaResolver(std::string mediaDir, std::string sceneDir, double sceneFps,
                  std::unordered_map<int64_t, VideoLayerTiming> layerTimings,
                  std::unordered_map<std::string, sk_sp<SkImage>> preloadedImages)
        : fMediaDir(std::move(mediaDir)),
          fSceneDir(std::move(sceneDir)),
          fSceneFps(sceneFps > 0 ? sceneFps : 30.0),
          fLayerTimings(std::move(layerTimings)),
          fCache(std::move(preloadedImages)) {}

    void setCurrentTimeMs(double ms) { fCurrentTimeMs = ms; }

    sk_sp<SkImage> resolve(const std::string& uri, int64_t layerId) {
        if (uri.empty()) return nullptr;

        // 1. Preloaded model/material textures or cached raster images
        auto it = fCache.find(uri);
        if (it != fCache.end()) return it->second;

        std::string cleaned = StripScheme(uri);

        // 2. Pre-extracted video frame directory with per-layer inTime/speed/loop/retime
        if (auto vid = resolveVideoFrame(cleaned, layerId, 0)) return vid;

        fs::path found = ResolveAssetPath(uri, fMediaDir, fSceneDir);
        if (auto img = DecodeRasterFile(found)) {
            fCache[uri] = img;
            return img;
        }
        fCache[uri] = nullptr;
        return nullptr;
    }

    sk_sp<SkImage> resolvePast(const std::string& uri, int64_t layerId, int copy) {
        if (uri.empty() || copy <= 0) return nullptr;
        return resolveVideoFrame(StripScheme(uri), layerId, copy);
    }

private:
    sk_sp<SkImage> decodeVideoFileAtMs(const fs::path& vidPath, double localMs) {
        int frameIdx = std::max(0, static_cast<int>(std::floor(localMs / 1000.0 * fSceneFps)));
        std::string key = vidPath.string() + "@" + std::to_string(frameIdx);
        if (auto vit = fVideoCache.find(key); vit != fVideoCache.end()) return vit->second;

        auto runFfmpeg = [&](double sec) -> sk_sp<SkImage> {
            char secBuf[64];
            std::snprintf(secBuf, sizeof(secBuf), "%.4f", std::max(0.0, sec));
            std::string pStr = vidPath.string();
#ifdef _WIN32
            std::string quoted = "\"" + pStr + "\"";
#else
            std::string quoted = "'";
            for (char c : pStr) {
                if (c == '\'') quoted += "'\\''";
                else quoted += c;
            }
            quoted += "'";
#endif
            std::string cmd = std::string("ffmpeg -nostdin -v error -ss ") + secBuf +
                              " -i " + quoted +
                              " -frames:v 1 -f image2pipe -vcodec png -compression_level 1 -";
            FILE* pipe = AMX_POPEN(cmd.c_str(), AMX_POPEN_READ);
            if (!pipe) return nullptr;
            std::vector<uint8_t> buf;
            buf.reserve(262144);
            uint8_t chunk[16384];
            size_t n = 0;
            while ((n = std::fread(chunk, 1, sizeof(chunk), pipe)) > 0) {
                buf.insert(buf.end(), chunk, chunk + n);
            }
            AMX_PCLOSE(pipe);
            if (buf.empty()) return nullptr;
            return DecodeRasterBytes(buf.data(), buf.size());
        };

        double seekSec = static_cast<double>(frameIdx) / fSceneFps;
        sk_sp<SkImage> img = runFfmpeg(seekSec);
        if (!img && seekSec > 0.05) {
            // Clamp fallback if timestamp slightly exceeds end of stream
            img = runFfmpeg(std::max(0.0, seekSec - 0.1));
            if (!img) img = runFfmpeg(0.0);
        }
        if (fVideoCache.size() >= 48) fVideoCache.clear();
        fVideoCache[key] = img;
        return img;
    }

    sk_sp<SkImage> resolveVideoFrame(const std::string& cleaned, int64_t layerId, int pastSteps) {
        std::string base = BaseNameOf(cleaned);
        auto dot = base.find_last_of('.');
        std::string stem = dot == std::string::npos ? base : base.substr(0, dot);
        std::string ext = dot == std::string::npos ? "" : ToLowerAscii(base.substr(dot));

        double localMs = fCurrentTimeMs;
        auto sit = fLayerTimings.find(layerId);
        if (sit != fLayerTimings.end()) {
            const auto& vt = sit->second;
            double evalMs = fCurrentTimeMs;
            if (vt.parentGroup) {
                evalMs = am::NestedTime(*vt.parentGroup, fCurrentTimeMs);
                localMs = std::max(0.0, evalMs - static_cast<double>(vt.absStartMs - vt.parentGroup->startTime));
            } else {
                localMs = std::max(0.0, evalMs - static_cast<double>(vt.absStartMs));
            }
            localMs = localMs * vt.speed + static_cast<double>(vt.inTimeMs);
            if (vt.loop && vt.outTimeMs > vt.inTimeMs) {
                double span = static_cast<double>(vt.outTimeMs - vt.inTimeMs);
                localMs = static_cast<double>(vt.inTimeMs) + std::fmod(std::max(0.0, localMs - vt.inTimeMs), span);
            } else if (vt.outTimeMs > vt.inTimeMs) {
                localMs = std::min(localMs, static_cast<double>(vt.outTimeMs));
            }
        }
        if (pastSteps > 0) {
            localMs = std::max(0.0, localMs - static_cast<double>(pastSteps) * (1000.0 / fSceneFps));
        }

        fs::path frameDir;
        std::error_code ec;
        if (!fMediaDir.empty() && fs::is_directory(fs::path(fMediaDir) / (stem + "_frames"), ec)) {
            frameDir = fs::path(fMediaDir) / (stem + "_frames");
        } else if (!fSceneDir.empty() && fs::is_directory(fs::path(fSceneDir) / (stem + "_frames"), ec)) {
            frameDir = fs::path(fSceneDir) / (stem + "_frames");
        }

        if (!frameDir.empty()) {
            int idx = std::max(1, static_cast<int>(std::floor(localMs / 1000.0 * fSceneFps)) + 1);
            char buf[64];
            std::snprintf(buf, sizeof(buf), "frame_%06d.png", idx);
            fs::path fp = frameDir / buf;
            if (!fs::is_regular_file(fp, ec)) {
                fp = frameDir / "frame_000001.png";
                if (!fs::is_regular_file(fp, ec)) return nullptr;
            }
            std::string key = fp.string();
            if (auto vit = fVideoCache.find(key); vit != fVideoCache.end()) return vit->second;
            if (auto img = DecodeRasterFile(fp)) {
                if (fVideoCache.size() >= 48) fVideoCache.clear();
                fVideoCache[key] = img;
                return img;
            }
            return nullptr;
        }

        // Direct on-demand FFmpeg frame decode when <stem>_frames/ has not been pre-extracted
        if (ext == ".mp4" || ext == ".mov" || ext == ".mkv" || ext == ".webm" || ext == ".avi" || ext == ".m4v") {
            fs::path vidPath = ResolveAssetPath(cleaned, fMediaDir, fSceneDir);
            if (!vidPath.empty()) {
                return decodeVideoFileAtMs(vidPath, localMs);
            }
        }
        return nullptr;
    }

    std::string fMediaDir;
    std::string fSceneDir;
    double fSceneFps = 30.0;
    double fCurrentTimeMs = 0.0;
    std::unordered_map<int64_t, VideoLayerTiming> fLayerTimings;
    std::unordered_map<std::string, sk_sp<SkImage>> fCache;
    std::unordered_map<std::string, sk_sp<SkImage>> fVideoCache;
};

bool LoadEffectsFile(am::EffectRuntime* runtime, const std::string& path, bool quiet, int* loaded, int* failed) {
    std::ifstream lines(path);
    if (!lines) {
        std::fprintf(stderr, "Cannot open effects file: %s\n", path.c_str());
        return false;
    }
    std::string line;
    while (std::getline(lines, line)) {
        if (line.empty()) continue;
        const std::string status = runtime->load(line);
        if (status == "ok") {
            (*loaded)++;
        } else {
            (*failed)++;
            if (!quiet && *failed <= 5) {
                std::fprintf(stderr, "[warn] effect load: %s\n", status.substr(0, status.find('\n')).c_str());
            }
        }
    }
    return true;
}

bool WritePng(const std::string& path, const SkPixmap& pixmap) {
    fs::path p(path);
    if (p.has_parent_path()) {
        std::error_code ec;
        fs::create_directories(p.parent_path(), ec);
    }
    fs::path tmpPath = p;
    tmpPath += ".tmp";
    std::string tmpStr = tmpPath.string();
    {
        SkFILEWStream out(tmpStr.c_str());
        if (!out.isValid()) {
            std::fprintf(stderr, "Failed to open PNG output: %s\n", path.c_str());
            return false;
        }
        SkPngEncoder::Options opts;
        opts.fZLibLevel = 3;
        if (!SkPngEncoder::Encode(&out, pixmap, opts)) {
            std::error_code ec;
            fs::remove(tmpPath, ec);
            return false;
        }
        out.flush();
    }
    std::error_code ec;
    fs::rename(tmpPath, p, ec);
    if (ec) {
        fs::remove(p, ec);
        ec.clear();
        fs::rename(tmpPath, p, ec);
        if (ec) {
            fs::remove(tmpPath, ec);
            std::fprintf(stderr, "Failed to finalize PNG output: %s\n", path.c_str());
            return false;
        }
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, &args)) return 2;

    // 1. Load core + optional extra effect packs
    am::EffectRuntime runtime;
    int loaded = 0, failed = 0;
    if (!LoadEffectsFile(&runtime, args.effectsPath, args.quiet, &loaded, &failed)) return 1;
    for (const auto& extra : args.extraEffects) {
        if (!LoadEffectsFile(&runtime, extra, args.quiet, &loaded, &failed)) return 1;
    }
    if (!args.quiet) {
        std::fprintf(stderr, "[amx_render] Loaded %d effects (%d warnings)\n", loaded, failed);
    }

    // 2. Parse XML scene
    const std::string xmlText = ReadFile(args.scenePath);
    if (xmlText.empty()) {
        std::fprintf(stderr, "Cannot read scene XML: %s\n", args.scenePath.c_str());
        return 1;
    }
    am::Scene scene;
    std::string parseError;
    if (!am::ParseScene(xmlText, &scene, &parseError)) {
        std::fprintf(stderr, "Scene XML parse error: %s\n", parseError.c_str());
        return 1;
    }
    NormalizeParsedLayers(scene.layers);

    const int width = args.width > 0 ? args.width : (scene.width > 0 ? scene.width : 1080);
    const int height = args.height > 0 ? args.height : (scene.height > 0 ? scene.height : 1080);
    const double fps = args.fps > 0.0 ? args.fps : (scene.fps > 0 ? (double)scene.fps : 30.0);
    const double totalMs = scene.totalTime > 0 ? (double)scene.totalTime : 5000.0;

    const SkImageInfo info = SkImageInfo::Make(
        width, height, kRGBA_8888_SkColorType, kPremul_SkAlphaType, SkColorSpace::MakeSRGB());
    sk_sp<SkSurface> surface = SkSurfaces::Raster(info);
    if (!surface) {
        std::fprintf(stderr, "Failed to create Skia raster surface %dx%d\n", width, height);
        return 1;
    }

    std::string sceneDir = fs::path(args.scenePath).has_parent_path()
        ? fs::path(args.scenePath).parent_path().string()
        : ".";
    std::unordered_map<int64_t, XmlVideoAttrs> xmlVideoAttrs;
    if (auto rawRoot = am::ParseXml(xmlText, nullptr)) {
        CollectXmlVideoAttrs(*rawRoot, &xmlVideoAttrs);
    }
    std::unordered_map<int64_t, VideoLayerTiming> layerTimings;
    std::unordered_map<std::string, sk_sp<SkImage>> preloadedImages;
    IndexLayersAndModels(scene.layers, 0, nullptr, xmlVideoAttrs, &layerTimings, &preloadedImages,
                         args.mediaDir, sceneDir, args.quiet);

    MediaResolver resolver(args.mediaDir, sceneDir, fps, std::move(layerTimings), std::move(preloadedImages));
    const am::MediaPictures pictures = [&](const std::string& uri, int64_t layerId) {
        return resolver.resolve(uri, layerId);
    };

    am::LayerEffects fx;
    fx.active = [&](const am::Layer& l) { return runtime.active(l); };
    fx.lifted = [&](const am::Layer& l) { return runtime.lifted(l); };
    fx.behind = [&](const am::Layer& l) { return runtime.behind(l); };
    fx.spills = [&](const am::Layer& l, double t) { return runtime.spills(l, t); };
    fx.wraps = [&](const am::Layer& l) { return runtime.wraps(l); };
    fx.reach = [&](const am::Layer& l, double t) { return runtime.reach(l, t); };
    fx.steady = [&](const am::Layer& l, float from, float to) { return runtime.steady(l, from, to); };
    fx.turn = [&](const am::Layer& l, double t, SkPoint corners[4]) { return runtime.turnCorners(l, t, corners); };
    fx.past = [&](const std::string& uri, int64_t id, int copy, float /*gain*/) {
        return resolver.resolvePast(uri, id, copy);
    };
    fx.draw = [&](SkCanvas* canvas, const am::Scene& s, const am::Layer& l, double time, const SkRect& area,
                  const SkMatrix& placed, const std::function<void(SkCanvas*)>& source,
                  const std::function<void(SkCanvas*)>& below, const std::function<void(SkCanvas*)>& over) {
        return runtime.draw(canvas, s, l, time, area, placed, source, below, nullptr, nullptr, 0, over);
    };

    am::SetCameraView(true);
    am::SetFastShutterBlur(args.fastBlur);

    std::vector<uint8_t> pixels(static_cast<size_t>(width) * height * 4);
    auto renderAt = [&](double ms) {
        resolver.setCurrentTimeMs(ms);
        SkCanvas* canvas = surface->getCanvas();
        canvas->save();
        canvas->clear(args.bgColor);
        if (scene.width > 0 && scene.height > 0) {
            canvas->scale(static_cast<float>(width) / scene.width, static_cast<float>(height) / scene.height);
        }
        am::DrawScene(canvas, scene, ms, pictures, &fx);
        canvas->restore();
        surface->readPixels(info, pixels.data(), static_cast<size_t>(width) * 4, 0, 0);
    };

    if (args.mode == "still") {
        if (args.outPath.empty()) {
            std::fprintf(stderr, "Error: --out is required for --mode still\n");
            return 2;
        }
        renderAt(args.timeMs);
        SkPixmap pm(info, pixels.data(), static_cast<size_t>(width) * 4);
        if (!WritePng(args.outPath, pm)) return 1;
        if (!args.quiet) {
            std::fprintf(stderr, "[amx_render] Wrote still %dx%d @ %.1fms -> %s\n",
                         width, height, args.timeMs, args.outPath.c_str());
        }
        return 0;
    }

    if (args.mode == "frames") {
        if (args.outDir.empty()) {
            std::fprintf(stderr, "Error: --out-dir is required for --mode frames\n");
            return 2;
        }
        double toMs = args.toMs >= 0.0 ? args.toMs : totalMs;
        double step = args.stepMs > 0.0 ? args.stepMs : (1000.0 / fps);
        fs::create_directories(args.outDir);
        int idx = 0;
        for (double t = args.fromMs; t <= toMs + 0.01; t += step, idx++) {
            renderAt(t);
            SkPixmap pm(info, pixels.data(), static_cast<size_t>(width) * 4);
            char name[64];
            std::snprintf(name, sizeof(name), "frame_%06d.png", idx);
            if (!WritePng((fs::path(args.outDir) / name).string(), pm)) return 1;
        }
        if (!args.quiet) {
            std::fprintf(stderr, "[amx_render] Wrote %d frames to %s\n", idx, args.outDir.c_str());
        }
        return 0;
    }

    if (args.mode == "times") {
        if (args.outDir.empty() || args.timesFile.empty()) {
            std::fprintf(stderr, "Error: --times-file and --out-dir are required for --mode times\n");
            return 2;
        }
        std::ifstream tf(args.timesFile);
        if (!tf) {
            std::fprintf(stderr, "Cannot open --times-file: %s\n", args.timesFile.c_str());
            return 1;
        }
        fs::create_directories(args.outDir);
        std::string line;
        int idx = 0;
        while (std::getline(tf, line)) {
            if (line.empty()) continue;
            double t = std::strtod(line.c_str(), nullptr);
            renderAt(t);
            SkPixmap pm(info, pixels.data(), static_cast<size_t>(width) * 4);
            char name[64];
            std::snprintf(name, sizeof(name), "frame_%06d.png", idx);
            if (!WritePng((fs::path(args.outDir) / name).string(), pm)) return 1;
            idx++;
        }
        if (!args.quiet) {
            std::fprintf(stderr, "[amx_render] Wrote %d dirty frame(s) to %s\n", idx, args.outDir.c_str());
        }
        return 0;
    }

    if (args.mode == "raw-stream") {
#ifdef _WIN32
        _setmode(_fileno(stdout), _O_BINARY);
#endif
        double toMs = args.toMs >= 0.0 ? args.toMs : totalMs;
        double step = 1000.0 / fps;
        int totalFrames = std::max(1, static_cast<int>(std::ceil((toMs - args.fromMs) / step)));
        for (int f = 0; f < totalFrames; f++) {
            double t = args.fromMs + f * step;
            renderAt(t);
            size_t wrote = std::fwrite(pixels.data(), 1, pixels.size(), stdout);
            if (wrote != pixels.size()) {
                std::fprintf(stderr, "stdout pipe closed at frame %d/%d\n", f, totalFrames);
                return 1;
            }
            if (!args.quiet && (f % 30 == 0 || f + 1 == totalFrames)) {
                std::fprintf(stderr, "[amx_render] frame %d/%d (%.1fms)\n", f + 1, totalFrames, t);
            }
        }
        std::fflush(stdout);
        return 0;
    }

    std::fprintf(stderr, "Unknown --mode: %s (expected still | frames | times | raw-stream)\n", args.mode.c_str());
    return 2;
}
