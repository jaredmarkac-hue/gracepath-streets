import Foundation

// Countries outside the United States, and what is different about reading their streets.
//
// Which country a street is in comes from where it is, so nothing has to be set, and everything
// read in the United States comes out exactly as it always has.

enum WorldLand: Sendable, Equatable {
    case home, japan, thailand

    /// Rough boxes are enough: the two countries are far from each other and from home, and the
    /// packs hold only tiles inside the real borders.
    static func at(lat: Double, lng: Double) -> WorldLand {
        if lng > 122, lng < 154.5, lat > 20, lat < 46 { return .japan }
        if lng > 97, lng < 106, lat > 5.4, lat < 20.7 { return .thailand }
        return .home
    }

    /// Cars keep left in both.
    var keepsLeft: Bool { self != .home }

    /// The name to show in English letters, and the name in the country's own script.
    /// `local` is nil when the map has only one of them. `shown` falls back to the local script.
    func names(_ tags: [String: String], key: String = "name") -> (shown: String?, local: String?) {
        func tag(_ k: String) -> String? {
            guard let v = tags[k]?.trimmingCharacters(in: .whitespacesAndNewlines), !v.isEmpty else { return nil }
            return v
        }
        guard self != .home else { return (tag(key), nil) }
        let own = self == .japan ? "ja" : "th"
        let raw = tag(key)
        let local = [tag("\(key):\(own)"), raw].compactMap { $0 }.first { !WorldLand.isLatin($0) }
            .map { WorldLand.localPart($0) ?? $0 }
        var shown = tag("\(key):en") ?? tag("\(key):\(own)-Latn") ?? tag("\(key):\(own)_rm")
        if shown == nil, key == "name", let i = tag("int_name"), WorldLand.isLatin(i) { shown = i }
        if shown == nil, let raw, WorldLand.isLatin(raw) { shown = raw }
        // "Lumphini Park (สวนลุมพินี)": the part in our letters is the English name.
        if shown == nil, let raw { shown = WorldLand.latinPart(raw) }
        if shown == nil, self == .japan {
            for k in ["ja-Hira", "ja_kana", "ja-Kana", "ja-Hrkt"] {
                if let kana = tag("\(key):\(k)"), let read = Kana.latin(kana) {
                    shown = read
                    break
                }
            }
        }
        if let shown, WorldLand.isLatin(shown) { return (shown, local) }
        return (local ?? raw, nil)
    }

    /// Nothing in it from another script: letters with accents are fine.
    static func isLatin(_ s: String) -> Bool {
        var letters = false
        for u in s.unicodeScalars {
            if u.value >= 0x250 && !(0x1E00...0x1EFF).contains(u.value) && !(0x2000...0x206F).contains(u.value) { return false }
            if u.properties.isAlphabetic || (0x30...0x39).contains(u.value) { letters = true }
        }
        return letters
    }

    /// The name in our letters when a name is written both ways, or nil.
    static func latinPart(_ s: String) -> String? {
        let parts = s.split(whereSeparator: { "()（）/／|".contains($0) }).map { $0.trimmingCharacters(in: .whitespaces) }
        guard parts.count >= 2 else { return nil }
        return parts.first { part in isLatin(part) && part.unicodeScalars.filter { $0.properties.isAlphabetic }.count >= 4 }
    }

    /// The name in the country's own script when a name is written both ways, or nil.
    static func localPart(_ s: String) -> String? {
        guard latinPart(s) != nil else { return nil }
        return s.split(whereSeparator: { "()（）/／|".contains($0) }).map { $0.trimmingCharacters(in: .whitespaces) }
            .first { part in !part.isEmpty && part.unicodeScalars.allSatisfy { $0.value >= 0x250 || !$0.properties.isAlphabetic } && !isLatin(part) }
    }

    /// "50" or "50 km/h" as 50. A bare number is kilometers an hour by the map's own rules, and
    /// neither country has another unit.
    func speedLimit(_ raw: String?) -> UInt8? {
        guard self != .home, var text = raw?.trimmingCharacters(in: .whitespaces).lowercased() else { return nil }
        for unit in ["km/h", "kmh", "kph"] where text.hasSuffix(unit) {
            text = String(text.dropLast(unit.count)).trimmingCharacters(in: .whitespaces)
        }
        guard let value = Int(text), (10...120).contains(value) else { return nil }
        return UInt8(value)
    }

    /// How many lanes a road of each kind usually has, and how wide, when the map doesn't say.
    /// Streets in both countries are far narrower than at home: a Tokyo side street is 4 meters.
    func usual(rank: UInt8, oneway: Bool) -> (lanes: Int, width: Double) {
        switch (self, rank) {
        case (.thailand, 0): return (3, 12.5)
        case (.thailand, 1): return oneway ? (3, 11.5) : (4, 15)
        case (.thailand, 2): return oneway ? (3, 11.5) : (2, 8.5)
        case (.thailand, 3), (.thailand, 4): return oneway ? (2, 7.5) : (2, 8)
        case (.thailand, 5): return oneway ? (1, 4.5) : (2, 5.5)
        case (.thailand, 7): return (1, 5)
        case (_, 0): return (2, 9)
        case (_, 1), (_, 2): return oneway ? (2, 7.5) : (2, 8.5)
        case (_, 3): return oneway ? (1, 5) : (2, 8)
        case (_, 4): return oneway ? (1, 4.5) : (2, 7)
        case (_, 5): return oneway ? (1, 4) : (2, 4.5)
        case (_, 7): return (1, 5)
        default: return (1, 3.5)
        }
    }

    /// The width of a road the map does count the lanes of.
    func width(lanes: Int, rank: UInt8) -> Double {
        let lane = self == .thailand ? 3.3 : 3.1
        return Double(lanes) * (rank >= 5 ? lane - 0.2 : lane) + (rank <= 3 ? 1.6 : 1)
    }

    /// The width classes brought into Japan's map from an older survey: "3.0m～5.5m". The middle is
    /// used, and only to size the road.
    static func surveyWidth(_ raw: String?) -> Double? {
        guard let raw else { return nil }
        let numbers = raw.replacingOccurrences(of: "m", with: " ").split(whereSeparator: { !($0.isNumber || $0 == ".") }).compactMap { Double($0) }
        guard let low = numbers.first, low > 0 else { return nil }
        if numbers.count >= 2, numbers[1] > low { return max(3, min(16, (low + numbers[1]) / 2)) }
        return max(3, min(16, low))
    }
}

/// Japanese written in kana, the way a name is read aloud, in our letters: "めいじどおり" as "Meiji Dori".
enum Kana {
    private static let pairs: [String: String] = {
        var out: [String: String] = [:]
        let rows = [
            ("", "あいうえお", ["a", "i", "u", "e", "o"]), ("", "かきくけこ", ["ka", "ki", "ku", "ke", "ko"]),
            ("", "さしすせそ", ["sa", "shi", "su", "se", "so"]), ("", "たちつてと", ["ta", "chi", "tsu", "te", "to"]),
            ("", "なにぬねの", ["na", "ni", "nu", "ne", "no"]), ("", "はひふへほ", ["ha", "hi", "fu", "he", "ho"]),
            ("", "まみむめも", ["ma", "mi", "mu", "me", "mo"]), ("", "やゆよ", ["ya", "yu", "yo"]),
            ("", "らりるれろ", ["ra", "ri", "ru", "re", "ro"]), ("", "わゐゑをん", ["wa", "i", "e", "o", "n"]),
            ("", "がぎぐげご", ["ga", "gi", "gu", "ge", "go"]), ("", "ざじずぜぞ", ["za", "ji", "zu", "ze", "zo"]),
            ("", "だぢづでど", ["da", "ji", "zu", "de", "do"]), ("", "ばびぶべぼ", ["ba", "bi", "bu", "be", "bo"]),
            ("", "ぱぴぷぺぽ", ["pa", "pi", "pu", "pe", "po"]), ("", "ぁぃぅぇぉ", ["a", "i", "u", "e", "o"]),
            ("", "ゔ", ["vu"]),
        ]
        for (_, kana, latin) in rows { for (k, l) in zip(kana, latin) { out[String(k)] = l } }
        let small: [(Character, String)] = [("ゃ", "a"), ("ゅ", "u"), ("ょ", "o")]
        let heads: [(Character, String)] = [("き", "ky"), ("し", "sh"), ("ち", "ch"), ("に", "ny"), ("ひ", "hy"), ("み", "my"),
                                            ("り", "ry"), ("ぎ", "gy"), ("じ", "j"), ("び", "by"), ("ぴ", "py"), ("ぢ", "j")]
        for (h, l) in heads { for (s, v) in small { out[String(h) + String(s)] = l + v } }
        return out
    }()

    /// Nil when something in it isn't kana.
    static func latin(_ raw: String) -> String? {
        // Katakana sits 0x60 above hiragana.
        var chars: [Character] = []
        for u in raw.precomposedStringWithCanonicalMapping.unicodeScalars {
            if (0x30A1...0x30F4).contains(u.value), let h = Unicode.Scalar(u.value - 0x60) { chars.append(Character(h)) } else { chars.append(Character(u)) }
        }
        var out = "", double = false, i = 0
        while i < chars.count {
            let c = chars[i]
            if c == " " || c == "　" || c == "・" { out += " "; i += 1; continue }
            if c == "ー" { i += 1; continue }
            if c == "っ" { double = true; i += 1; continue }
            var piece: String?
            if i + 1 < chars.count, let two = pairs[String(c) + String(chars[i + 1])] { piece = two; i += 2 } else if let one = pairs[String(c)] { piece = one; i += 1 } else if c.isASCII, c.isLetter || c.isNumber || c == "-" { piece = String(c); i += 1 }
            guard var p = piece else { return nil }
            if double {
                p = (p.hasPrefix("ch") ? "t" : String(p.prefix(1))) + p
                double = false
            }
            out += p
        }
        // Long vowels are written short on Japan's own signs: "Dori", "Tokyo".
        for (long, short) in [("ou", "o"), ("oo", "o"), ("uu", "u")] { out = out.replacingOccurrences(of: long, with: short) }
        let words = out.split(separator: " ").map { word -> String in
            var w = word.prefix(1).uppercased() + word.dropFirst()
            // "Takeshitadori" as the street's own signs write it: "Takeshita-dori".
            for end in ["dori", "kaido"] where w.count > end.count + 2 && w.hasSuffix(end) && !w.hasSuffix("-" + end) {
                w = w.dropLast(end.count) + "-" + end
            }
            return w
        }
        return words.isEmpty ? nil : words.joined(separator: " ")
    }
}
