import Foundation

// MARK: - Wire format (OpenStreetMap Overpass, "out tags geom")

private struct OverpassPoint: Decodable, Sendable {
    let lat: Double
    let lon: Double
}

private struct OverpassMember: Decodable, Sendable {
    let type: String?
    let role: String?
    let geometry: [OverpassPoint?]?
}

private struct OverpassWorldElement: Decodable, Sendable {
    let type: String
    let lat: Double?
    let lon: Double?
    let geometry: [OverpassPoint?]?
    let tags: [String: String]?
    let members: [OverpassMember]?
}

/// One item of an answer. An item that can't be read is skipped, so it can't spoil the rest.
private struct OverpassWorldItem: Decodable, Sendable {
    let element: OverpassWorldElement?

    init(from decoder: Decoder) throws {
        element = try? OverpassWorldElement(from: decoder)
    }
}

private struct OverpassWorldResponse: Decodable, Sendable {
    let elements: [OverpassWorldItem]
    let remark: String?
}

/// Reads an OpenStreetMap answer and sorts what it holds into world tiles.
enum WorldParser {
    /// The road types the world draws.
    static let highways = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"

    /// Paths for people. Only their bridges are kept, for driving under.
    static let footways = "footway|cycleway|path|pedestrian"
    /// The most trees kept for one tile.
    static let maxTrees = 600

    /// The question sent to OpenStreetMap for a set of tiles.
    /// `basics` asks only for streets and buildings: a short question for when the servers are struggling.
    static func query(tiles: [String], basics: Bool = false) -> String? {
        var ways = ""
        var relations = ""
        for key in tiles {
            guard let b = WorldTiles.bounds(key) else { continue }
            let box = String(format: "(%.4f,%.4f,%.4f,%.4f)", b.s, b.w, b.n, b.e)
            ways += "way[\"building\"]\(box);"
            ways += "way[\"highway\"~\"^(\(highways))$\"]\(box);"
            if basics { continue }
            ways += "way[\"leisure\"~\"^(park|pitch|golf_course|playground|garden)$\"]\(box);"
            ways += "way[\"landuse\"~\"^(grass|meadow|recreation_ground|village_green|forest|cemetery)$\"]\(box);"
            ways += "way[\"natural\"~\"^(water|wood|scrub|grassland)$\"]\(box);"
            ways += "way[\"amenity\"=\"parking\"]\(box);"
            // Trees the map marks, one by one or as rows, and foot bridges that cross over the streets.
            ways += "node[\"natural\"=\"tree\"]\(box);"
            ways += "way[\"natural\"=\"tree_row\"]\(box);"
            ways += "way[\"highway\"~\"^(\(footways))$\"][\"bridge\"]\(box);"
            // Things standing by the road: traffic lights, stop signs and license plate cameras.
            ways += "node[\"highway\"~\"^(traffic_signals|stop)$\"]\(box);"
            ways += "node[\"man_made\"=\"surveillance\"][\"surveillance:type\"=\"ALPR\"]\(box);"
            // Named places: businesses, gas stations, schools and the like.
            for key in ["amenity", "shop", "tourism", "leisure"] {
                ways += "node[\"\(key)\"][\"name\"]\(box);"
            }
            for key in ["amenity", "shop", "tourism"] {
                ways += "way[\"\(key)\"][\"name\"]\(box);"
            }
            ways += "node[\"amenity\"=\"fuel\"]\(box);"
            ways += "way[\"amenity\"=\"fuel\"]\(box);"
            relations += "relation[\"building\"]\(box);"
            relations += "relation[\"leisure\"~\"^(park|golf_course)$\"]\(box);"
        }
        guard !ways.isEmpty else { return nil }
        if basics { return "[out:json][timeout:20];(\(ways))->.w;.w out tags geom;" }
        return "[out:json][timeout:25];(\(ways))->.w;.w out tags geom;(\(relations))->.r;.r out geom;"
    }

    /// Returns one tile per requested key (empty where the map has nothing),
    /// or nil when the answer can't be trusted and should be asked for again.
    static func parse(_ data: Data, tiles: [String]) -> [String: WorldTile]? {
        guard let body = try? JSONDecoder().decode(OverpassWorldResponse.self, from: data) else { return nil }
        if let remark = body.remark?.lowercased(), remark.contains("error") || remark.contains("timed out") { return nil }

        var out: [String: WorldTile] = [:]
        for key in tiles { out[key] = WorldTile() }

        for item in body.elements {
            guard let el = item.element else { continue }
            var tags = el.tags ?? [:]
            if el.type == "way" {
                var pts = points(el.geometry)
                guard pts.count >= 2 else { continue }
                // Abroad, a one-way street drawn against its traffic is turned around, so every
                // one-way line runs the way the cars do.
                if tags["oneway"] == "-1", tags["highway"] != nil, WorldLand.at(lat: pts[0].0, lng: pts[0].1) != .home {
                    pts.reverse()
                    tags = turnedAround(tags)
                }
                if let kind = tags["building"], kind != "no" {
                    addBuilding(pts, tags: tags, into: &out)
                    addPlace(at: middle(pts), tags: tags, into: &out)
                } else if let highway = tags["highway"] {
                    if footways.split(separator: "|").contains(Substring(highway)) {
                        addOver(pts, tags: tags, into: &out)
                    } else {
                        addRoad(pts, highway: highway, tags: tags, into: &out)
                    }
                } else if let rail = tags["railway"], tags["natural"] == nil, tags["leisure"] == nil {
                    addRail(pts, kind: rail, tags: tags, into: &out)
                } else if tags["natural"] == "tree_row" {
                    addTreeRow(pts, into: &out)
                } else {
                    if let kind = areaKind(tags) {
                        addArea(pts, kind: kind, tags: kind == 2 ? [:] : tags, into: &out)
                    }
                    addPlace(at: middle(pts), tags: tags, into: &out)
                }
            } else if el.type == "node", let lat = el.lat, let lon = el.lon {
                if let rail = tags["railway"], addRailSpot(lat: lat, lng: lon, kind: rail, tags: tags, into: &out) {
                    continue
                } else if tags["natural"] == "tree" {
                    addTree(lat: lat, lng: lon, into: &out)
                } else if !addSpot(lat: lat, lng: lon, tags: tags, into: &out) {
                    addPlace(at: (lat, lon), tags: tags, into: &out)
                }
            } else if el.type == "relation", let kind = tags["building"], kind != "no" {
                // A building drawn as several outlines: keep each complete outer ring.
                var named = false
                for m in el.members ?? [] where m.type == "way" && (m.role ?? "outer") != "inner" {
                    let pts = points(m.geometry)
                    if pts.count >= 4 {
                        addBuilding(pts, tags: tags, into: &out)
                        if !named {
                            named = true
                            addPlace(at: middle(pts), tags: tags, into: &out)
                        }
                    }
                }
            } else if el.type == "relation", tags["leisure"] != nil {
                // A park drawn as several outlines: each complete outer ring is a patch of it.
                for m in el.members ?? [] where m.type == "way" && (m.role ?? "outer") != "inner" {
                    let pts = points(m.geometry)
                    if pts.count >= 4 { addArea(pts, kind: 0, tags: tags, into: &out) }
                }
            }
        }
        for key in tiles { raise(key, in: &out) }
        return out
    }

    /// Abroad, gives the buildings with no height of their own one that fits where they stand.
    private static func raise(_ key: String, in out: inout [String: WorldTile]) {
        guard let center = WorldTiles.center(key), let tile = out[key], !tile.buildings.isEmpty else { return }
        let land = WorldLand.at(lat: center.lat, lng: center.lng)
        guard land != .home else { return }
        let busy = Double((tile.places ?? []).count) / 150
        for (i, b) in tile.buildings.enumerated() where b.hs == nil && (b.k == 0 || b.k == 1 || b.k == 5) && b.p.count >= 6 {
            let pts = stride(from: 0, to: b.p.count - 1, by: 2).map { (Double(b.p[$0]) / 1e6, Double(b.p[$0 + 1]) / 1e6) }
            // A house stays a house in the middle of town.
            let tall = land.usualHeight(size: area(pts), busy: b.t == 1 ? 0 : busy)
            // Neighbors aren't all alike: up to a sixth taller or lower, the same each time the map is read.
            let wobble = Double((Int(b.p[0]) &* 31 &+ Int(b.p[1]) &* 17) & 0xFF) / 255 - 0.5
            out[key]?.buildings[i].h = Float(((tall * (1 + wobble / 3)) * 10).rounded() / 10)
        }
    }

    // MARK: Pieces

    private static func points(_ geometry: [OverpassPoint?]?) -> [(Double, Double)] {
        var out: [(Double, Double)] = []
        guard let geometry else { return out }
        out.reserveCapacity(geometry.count)
        for p in geometry {
            guard let p else { continue }
            if let last = out.last, abs(last.0 - p.lat) < 1e-7, abs(last.1 - p.lon) < 1e-7 { continue }
            out.append((p.lat, p.lon))
        }
        return out
    }

    private static func flatten(_ pts: [(Double, Double)]) -> [Int32] {
        var out: [Int32] = []
        out.reserveCapacity(pts.count * 2)
        for p in pts {
            out.append(Int32((p.0 * 1e6).rounded()))
            out.append(Int32((p.1 * 1e6).rounded()))
        }
        return out
    }

    /// A closed outline without its repeated last point, or nil when it isn't closed.
    private static func ring(_ pts: [(Double, Double)]) -> [(Double, Double)]? {
        guard pts.count >= 4, let first = pts.first, let last = pts.last,
              abs(first.0 - last.0) < 1e-7, abs(first.1 - last.1) < 1e-7 else { return nil }
        let open = Array(pts.dropLast())
        return open.count >= 3 && open.count <= 1500 ? open : nil
    }

    private static func centroidKey(_ pts: [(Double, Double)]) -> String {
        var lat = 0.0, lng = 0.0
        for p in pts { lat += p.0; lng += p.1 }
        let n = Double(max(1, pts.count))
        return WorldTiles.key(lat: lat / n, lng: lng / n)
    }

    /// Footprint area in square meters.
    private static func area(_ pts: [(Double, Double)]) -> Double {
        guard let first = pts.first else { return 0 }
        let kx = 111_320 * cos(first.0 * .pi / 180), ky = 111_320.0
        var sum = 0.0
        for i in 0..<pts.count {
            let a = pts[i], b = pts[(i + 1) % pts.count]
            let ax = (a.1 - first.1) * kx, ay = (a.0 - first.0) * ky
            let bx = (b.1 - first.1) * kx, by = (b.0 - first.0) * ky
            sum += ax * by - bx * ay
        }
        return abs(sum) / 2
    }

    private static func addBuilding(_ pts: [(Double, Double)], tags: [String: String], into out: inout [String: WorldTile]) {
        guard let ring = ring(pts) else { return }
        if tags["location"] == "underground" { return }
        if let layer = tags["layer"], let n = Int(layer), n < 0 { return }
        let key = centroidKey(ring)
        guard out[key] != nil else { return }
        let size = area(ring)
        guard size >= 6 else { return }
        var tags = tags
        if let kind = tags["building"], kind == "shrine" || kind == "pagoda" || kind == "monastery" || kind == "religious",
           WorldLand.at(lat: ring[0].0, lng: ring[0].1) != .home {
            tags["building"] = "temple"
        }
        var (height, kind) = buildingShape(tags: tags, area: size)
        let detail = buildingDetail(tags: tags)
        // A roof on posts with no height given: a gas station canopy when it is big, a carport when it is small.
        if detail.type == 11, detail.source == nil { height = size > 60 ? 5.2 : 2.8 }
        // A gas station's own building tagged as the station: treat it as its shop.
        if detail.type == nil, kind == 5, tags["shop"] != nil || tags["amenity"] == "restaurant" || tags["amenity"] == "fast_food" { kind = 1 }
        var building = WorldBuilding(h: height, k: kind, p: flatten(ring))
        building.t = isParkingStructure(tags) ? 12 : detail.type
        building.r = detail.roof
        building.hs = detail.source
        out[key]?.buildings.append(building)
    }

    /// A building the map calls a parking structure, either as its kind or as what it is used for.
    static func isParkingStructure(_ tags: [String: String]) -> Bool {
        if tags["building"] == "parking" { return true }
        return tags["amenity"] == "parking" && tags["parking"] == "multi-storey"
    }

    /// What the map says about a building beyond its outline. Each part is nil when the map is silent.
    static func buildingDetail(tags: [String: String]) -> (type: UInt8?, roof: UInt8?, source: UInt8?) {
        let type: UInt8?
        switch tags["building"] ?? "yes" {
        case "house", "detached", "residential", "semidetached_house", "terrace", "bungalow", "static_caravan", "cabin": type = 1
        case "apartments", "dormitory": type = 2
        case "retail", "commercial", "supermarket", "kiosk", "restaurant": type = 3
        case "office": type = 4
        case "industrial", "warehouse", "manufacture", "hangar": type = 5
        case "school", "university", "college", "kindergarten": type = 6
        case "church", "chapel", "cathedral", "mosque", "temple": type = 7
        case "hospital": type = 8
        case "garage", "garages", "shed", "hut", "greenhouse", "service": type = 9
        case "hotel": type = 10
        case "roof", "carport": type = 11
        default: type = nil
        }
        let roof: UInt8?
        switch tags["roof:shape"] {
        case "flat": roof = 1
        case "gabled", "gambrel", "saltbox": roof = 2
        case "hipped", "half-hipped", "mansard": roof = 3
        case "pyramidal", "dome", "onion", "cone": roof = 4
        case "skillion", "lean_to": roof = 5
        default: roof = nil
        }
        var source: UInt8?
        if meters(tags["height"]) ?? meters(tags["building:height"]) != nil {
            source = 2
        } else if let raw = tags["building:levels"], let levels = Double(raw.trimmingCharacters(in: .whitespaces)), levels > 0 {
            source = 1
        }
        return (type, roof, source)
    }

    // MARK: Named places

    /// The middle of a way's points.
    private static func middle(_ pts: [(Double, Double)]) -> (Double, Double) {
        var lat = 0.0, lng = 0.0
        var count = 0.0
        // A closed outline repeats its first point at the end; count it once.
        var list = pts
        if list.count > 2, let f = list.first, let l = list.last, abs(f.0 - l.0) < 1e-7, abs(f.1 - l.1) < 1e-7 { list.removeLast() }
        for p in list {
            lat += p.0
            lng += p.1
            count += 1
        }
        return count > 0 ? (lat / count, lng / count) : (0, 0)
    }

    /// A name fit to show: trimmed, and nil when empty or far too long.
    static func placeName(_ raw: String?) -> String? {
        guard let name = raw?.trimmingCharacters(in: .whitespacesAndNewlines), !name.isEmpty, name.count <= 60 else { return nil }
        return name
    }

    /// Which kind of place the map's tags describe, or nil for things that get no name on the map
    /// (parking, benches, mailboxes and so on).
    static func placeKind(_ tags: [String: String]) -> UInt8? {
        if let amenity = tags["amenity"] {
            switch amenity {
            case "fuel": return 0
            case "restaurant", "fast_food", "food_court", "ice_cream", "bar", "pub", "biergarten": return 1
            case "cafe": return 2
            case "pharmacy", "hospital", "clinic", "doctors", "dentist", "veterinary": return 6
            case "school", "college", "university", "kindergarten", "library": return 7
            case "place_of_worship": return 8
            case "bank": return 9
            case "post_office", "police", "fire_station", "townhall", "courthouse", "community_centre": return 10
            case "cinema", "theatre", "nightclub", "arts_centre": return 11
            case "charging_station": return 12
            case "car_wash", "car_rental", "childcare", "marketplace": return 13
            default: break
            }
        }
        if let shop = tags["shop"], shop != "no", shop != "vacant" {
            switch shop {
            case "supermarket", "convenience", "greengrocer", "wholesale", "grocery": return 3
            default: return 4
            }
        }
        if let tourism = tags["tourism"] {
            switch tourism {
            case "hotel", "motel", "hostel", "guest_house": return 5
            case "museum", "attraction", "theme_park", "zoo", "gallery", "aquarium": return 11
            default: break
            }
        }
        if let leisure = tags["leisure"] {
            switch leisure {
            case "fitness_centre", "sports_centre", "bowling_alley", "amusement_arcade", "miniature_golf", "water_park", "stadium", "ice_rink": return 11
            default: break
            }
        }
        // A named building with no business tags of its own: go by what kind of building it is.
        if tags["name"] != nil, let building = tags["building"] {
            switch building {
            case "supermarket": return 3
            case "retail", "commercial", "kiosk": return 4
            case "hotel": return 5
            case "hospital": return 6
            case "school", "university", "college", "kindergarten": return 7
            case "church", "chapel", "cathedral", "mosque", "temple": return 8
            case "civic", "public", "government", "fire_station": return 10
            case "apartments", "office", "industrial", "warehouse": return 13
            default: break
            }
        }
        return nil
    }

    private static func addPlace(at point: (Double, Double), tags: [String: String], into out: inout [String: WorldTile]) {
        guard let kind = placeKind(tags) else { return }
        // A gas station is worth showing even when the map only knows its brand, or nothing but that it sells gas.
        let land = WorldLand.at(lat: point.0, lng: point.1)
        let named = land.names(tags)
        var name = placeName(named.shown)
        if name == nil, kind == 0 {
            name = placeName(land.names(tags, key: "brand").shown) ?? placeName(land.names(tags, key: "operator").shown) ?? "Gas station"
        }
        guard let name else { return }
        let key = WorldTiles.key(lat: point.0, lng: point.1)
        guard out[key] != nil else { return }
        var place = WorldPlace(n: name, k: kind, p: [Int32((point.0 * 1e6).rounded()), Int32((point.1 * 1e6).rounded())])
        place.nl = placeName(named.local)
        if let number = tags["addr:housenumber"], let street = tags["addr:street"] {
            let line = "\(number) \(shortName(street))"
            if line.count <= 60 { place.a = line }
        }
        if out[key]?.places == nil { out[key]?.places = [] }
        if (out[key]?.places?.count ?? 0) < (land == .home ? 400 : 800) { out[key]?.places?.append(place) }
    }

    /// Height and kind for a building. The map's own height wins, then its floor
    /// count, then a typical height for that kind of building.
    static func buildingShape(tags: [String: String], area: Double) -> (Float, UInt8) {
        let type = tags["building"] ?? "yes"
        let kind: UInt8
        var typical: Double
        switch type {
        case "house", "detached", "residential", "semidetached_house", "terrace", "bungalow", "static_caravan", "cabin":
            kind = 0; typical = 5
        case "apartments", "dormitory", "hotel":
            kind = 0; typical = 11
        case "retail", "commercial", "supermarket", "kiosk", "restaurant":
            kind = 1; typical = 6.5
        case "office":
            kind = 1; typical = 10
        case "industrial", "warehouse", "manufacture", "hangar":
            kind = 2; typical = 9
        case "school", "university", "college", "hospital", "church", "chapel", "cathedral", "mosque", "temple",
             "civic", "public", "government", "fire_station", "kindergarten":
            kind = 3; typical = 8
        case "garage", "garages", "shed", "carport", "roof", "hut", "greenhouse", "service":
            kind = 4; typical = 3
        default:
            kind = 5
            typical = area < 350 ? 5 : (area < 2000 ? 6.5 : 9)
        }
        if let h = meters(tags["height"]) ?? meters(tags["building:height"]) {
            typical = h
        } else if let raw = tags["building:levels"], let levels = Double(raw.trimmingCharacters(in: .whitespaces)), levels > 0 {
            typical = levels * 3.2 + 1
        }
        return (Float(max(2.5, min(400, typical))), kind)
    }

    /// "12", "12 m", "12.5m", "40 ft" or "40'" as meters.
    static func meters(_ raw: String?) -> Double? {
        guard let raw = raw?.trimmingCharacters(in: .whitespaces).lowercased(), !raw.isEmpty else { return nil }
        var number = ""
        for ch in raw {
            if ch.isNumber || ch == "." { number.append(ch) } else { break }
        }
        guard let value = Double(number), value > 0 else { return nil }
        let feet = raw.contains("ft") || raw.contains("'") || raw.contains("feet")
        return feet ? value * 0.3048 : value
    }

    private static func addRoad(_ pts: [(Double, Double)], highway: String, tags: [String: String], into out: inout [String: WorldTile]) {
        if highway == "service", let s = tags["service"], s == "driveway" || s == "parking_aisle" || s == "drive-through" {
            if s == "driveway" { addDrive(pts, tags: tags, into: &out) }
            return
        }
        if tags["area"] == "yes" { return }
        // A road the map itself calls a tunnel is kept and marked, so the world can put a roof
        // over it. A road that is only covered for a moment (under a trail bridge, a gas station
        // roof, a building's upper floors) stays an ordinary road, and so does one that merely runs low.
        let tunnel = tags["tunnel"] == "yes"
        let below = tags["layer"].flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }.map { $0 < 0 } ?? false
        // Service ways underground are parking garages and loading docks: left out, as before.
        if highway == "service", tunnel || below { return }
        let land = WorldLand.at(lat: pts[0].0, lng: pts[0].1)
        guard let shape = roadShape(highway: highway, tags: tags, land: land) else { return }
        let abroad = land == .home ? nil : namesAbroad(tags, rank: shape.rank, land: land)
        let name = land == .home ? roadName(tags: tags, rank: shape.rank) : abroad?.n
        // Lanes are only kept when the map gives a count and it is clear how they split between the two directions.
        let split = shape.tagged ? laneSplit(total: Int(shape.lanes), oneway: shape.oneway, tags: tags) : nil
        // Turn arrows painted in each lane, kept only when they match the lane count.
        let rawForward = turnLanes(tags[shape.oneway ? "turn:lanes" : "turn:lanes:forward"] ?? (shape.oneway ? tags["turn:lanes:forward"] : nil), keepsLeft: land.keepsLeft)
        let rawBackward = shape.oneway ? nil : turnLanes(tags["turn:lanes:backward"], keepsLeft: land.keepsLeft)
        var turnsForward: [UInt8]?
        var turnsBackward: [UInt8]?
        if let split {
            if let t = rawForward, t.count == Int(split.forward) { turnsForward = t }
            if let t = rawBackward, t.count == Int(split.backward) { turnsBackward = t }
        }
        let parking = parkingSides(tags)
        let bikes = bikeLanes(tags, oneway: shape.oneway, keepsLeft: land.keepsLeft)
        // A bridge or overpass, and how many levels up the map puts it.
        var bridge: UInt8?
        if let b = tags["bridge"], b != "no" {
            let layer = tags["layer"].flatMap { Int($0.trimmingCharacters(in: .whitespaces)) } ?? 1
            bridge = UInt8(max(1, min(5, layer)))
        }
        var sidewalk: Bool?
        if let s = tags["sidewalk"], s == "no" || s == "none" { sidewalk = false }
        let limit = land == .home ? speedLimit(tags["maxspeed"]) : nil
        let limitAbroad = land.speedLimit(tags["maxspeed"])
        // What the exit sign for a freeway ramp says. It goes on the ramp's first piece only.
        var signWords: (number: String?, to: String?) = (nil, nil)
        if highway == "motorway_link" || highway == "trunk_link" { signWords = exitWords(tags) }
        var leadsLocal: String?
        if land != .home, let to = signWords.to {
            let other = exitWords(["destination": tags["destination:en"] ?? tags["destination:lang:en"] ?? ""]).to
            if let other { (signWords.to, leadsLocal) = (other, WorldLand.isLatin(to) ? nil : to) }
        }

        // Each stretch between two points goes to the tile its middle sits in, so a
        // road that crosses tiles is drawn once, with no gaps.
        var runKey: String?
        var run: [(Double, Double)] = []
        func flush() {
            if let k = runKey, run.count >= 2, out[k] != nil {
                var road = WorldRoad(c: shape.rank, w: shape.width, l: shape.lanes, o: shape.oneway, p: flatten(run))
                road.n = name
                if let split {
                    road.lt = true
                    road.lf = split.forward
                    road.lb = split.backward
                    road.tf = turnsForward
                    road.tb = turnsBackward
                }
                road.pk = parking
                road.kl = bikes.left
                road.kr = bikes.right
                road.b = bridge
                road.sw = sidewalk
                road.ms = limit
                road.e = signWords.number
                road.d = signWords.to
                if let abroad {
                    road.mk = limitAbroad
                    road.nl = abroad.nl
                    road.ne = abroad.ne
                    road.rf = abroad.rf
                    road.dl = signWords.to == nil ? nil : leadsLocal
                }
                if tunnel {
                    // Read first, then write: the tile can't be read and changed in one step.
                    var kept = out[k]?.tunnels ?? []
                    kept.append(road)
                    out[k]?.tunnels = kept
                } else {
                    out[k]?.roads.append(road)
                }
            }
            // The ramp's first piece has been dealt with, kept or not: later pieces carry no sign.
            if run.count >= 2 { signWords = (nil, nil) }
            run = []
        }
        for i in 0..<(pts.count - 1) {
            let a = pts[i], b = pts[i + 1]
            let k = WorldTiles.key(lat: (a.0 + b.0) / 2, lng: (a.1 + b.1) / 2)
            if k != runKey {
                flush()
                runKey = k
                run = [a]
            }
            run.append(b)
        }
        flush()
    }

    static func roadShape(highway: String, tags: [String: String], land: WorldLand = .home) -> (rank: UInt8, width: Float, lanes: UInt8, oneway: Bool, tagged: Bool)? {
        let oneway = tags["oneway"] == "yes" || tags["oneway"] == "1" || highway == "motorway" || tags["junction"] == "roundabout"
        let rank: UInt8
        var lanes: Int
        switch highway {
        case "motorway": rank = 0; lanes = 4
        case "trunk": rank = 1; lanes = oneway ? 3 : 4
        case "primary": rank = 2; lanes = oneway ? 3 : 5
        case "secondary": rank = 3; lanes = oneway ? 2 : 4
        case "tertiary": rank = 4; lanes = oneway ? 1 : 2
        case "unclassified", "residential", "living_street": rank = 5; lanes = oneway ? 1 : 2
        case "service": rank = 6; lanes = 1
        case "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link": rank = 7; lanes = 1
        default: return nil
        }
        if land != .home { lanes = land.usual(rank: rank, oneway: oneway).lanes }
        var tagged = false
        if let raw = tags["lanes"], let n = Int(raw.trimmingCharacters(in: .whitespaces)), (1...12).contains(n) {
            lanes = n
            tagged = true
        } else if let n = laneSum(tags, oneway: oneway) {
            // No total, but the map says how many go each way or lists them one by one.
            lanes = n
            tagged = true
        }
        var width: Double
        switch rank {
        case 5: width = tagged ? Double(lanes) * 3.4 + 2.2 : (oneway ? 6 : 9)
        case 6: width = tagged ? Double(lanes) * 3.2 + 1 : 5
        case 7: width = Double(lanes) * 3.6 + 2.6
        case 4: width = Double(lanes) * 3.5 + (oneway ? 2 : 4)
        default: width = Double(lanes) * 3.6 + 2
        }
        if land != .home {
            let plain = land.usual(rank: rank, oneway: oneway).width
            width = tagged ? land.width(lanes: lanes, rank: rank) : plain
            // A two-way side street marked with one lane is as wide as any other.
            if rank >= 5, rank != 7, tagged, lanes == 1, !oneway { width = max(3.5, min(width, plain)) }
            if !tagged, let w = WorldLand.surveyWidth(tags["yh:WIDTH"]) { width = w }
        }
        if let w = meters(tags["width"]), w >= (land == .home ? 3 : 2), w <= 60 { width = w }
        return (rank, Float(width), UInt8(max(1, min(12, lanes))), oneway, tagged)
    }

    /// "45 mph" as 45. Only a limit written in miles an hour counts: a bare number is
    /// kilometers an hour by the map's rules, and some mappers here mean miles by it,
    /// so it can't be trusted either way and is left out.
    static func speedLimit(_ raw: String?) -> UInt8? {
        guard let raw = raw?.trimmingCharacters(in: .whitespaces).lowercased(), raw.hasSuffix("mph") else { return nil }
        let number = raw.dropLast(3).trimmingCharacters(in: .whitespaces)
        guard let value = Int(number), value >= 5, value <= 85 else { return nil }
        return UInt8(value)
    }

    /// The exit number and destination the map gives a freeway ramp, each nil when it has none.
    /// The destination is kept short: at most two of the names on the sign, written the way signs do.
    static func exitWords(_ tags: [String: String]) -> (number: String?, to: String?) {
        var number: String?
        if let raw = tags["junction:ref"]?.trimmingCharacters(in: .whitespaces), !raw.isEmpty, raw.count <= 6 { number = raw }
        var to: String?
        if let raw = tags["destination:street"] ?? tags["destination"] ?? tags["destination:ref"] {
            let names = raw.split(separator: ";").map { shortName($0.trimmingCharacters(in: .whitespaces)) }.filter { !$0.isEmpty }
            let line = names.prefix(2).joined(separator: " / ")
            if !line.isEmpty, line.count <= 40 {
                to = line
            } else if let first = names.first, first.count <= 40 {
                to = first
            }
        }
        return (number, to)
    }

    /// The lane count of a road whose tags leave out the total: the two directions added up,
    /// or the lanes listed with their arrows. Nil when the map doesn't say.
    static func laneSum(_ tags: [String: String], oneway: Bool) -> Int? {
        func count(_ key: String) -> Int? {
            guard let raw = tags[key], let n = Int(raw.trimmingCharacters(in: .whitespaces)), (0...12).contains(n) else { return nil }
            return n
        }
        if oneway {
            let n = count("lanes:forward") ?? turnLanes(tags["turn:lanes"])?.count ?? turnLanes(tags["turn:lanes:forward"])?.count
            return n.flatMap { (1...12).contains($0) ? $0 : nil }
        }
        guard let forward = count("lanes:forward") ?? turnLanes(tags["turn:lanes:forward"])?.count,
              let backward = count("lanes:backward") ?? turnLanes(tags["turn:lanes:backward"])?.count else { return nil }
        let n = forward + backward + (count("lanes:both_ways") ?? 0)
        return (1...12).contains(n) ? n : nil
    }

    /// The bike lanes the map marks on each side of a road's line: 1 painted, 2 with a buffer,
    /// 3 behind a curb or posts, 4 a lane shared with cars. Nil for a side with none, for one
    /// the map draws as a path of its own beside the road, and for one that runs against a one-way street.
    static func bikeLanes(_ tags: [String: String], oneway: Bool, keepsLeft: Bool = false) -> (left: UInt8?, right: UInt8?) {
        func kind(_ side: String) -> UInt8? {
            let value = tags["cycleway:\(side)"] ?? tags["cycleway:both"] ?? (side == (keepsLeft ? "left" : "right") || !oneway ? tags["cycleway"] : nil)
            if oneway, tags["cycleway:\(side):oneway"] == "-1" { return nil }
            switch value {
            case "lane":
                let buffer = tags["cycleway:\(side):buffer"] ?? tags["cycleway:both:buffer"] ?? tags["cycleway:buffer"]
                if let buffer, buffer != "no", buffer != "0" { return 2 }
                let apart = tags["cycleway:\(side):separation:left"] ?? tags["cycleway:both:separation:left"] ?? tags["cycleway:\(side):separation"]
                if let apart, ["bollard", "flex_post", "vertical_panel", "kerb", "separation_kerb", "planter", "guard_rail", "jersey_barrier"].contains(apart) { return 3 }
                return 1
            case "track": return 3
            case "shared_lane": return 4
            default: return nil
            }
        }
        return (kind("left"), kind("right"))
    }

    /// How a road's lanes divide between the two directions, or nil when the map
    /// leaves that open (an odd count on a two-way road with nothing more said).
    static func laneSplit(total: Int, oneway: Bool, tags: [String: String]) -> (forward: UInt8, backward: UInt8)? {
        if oneway { return (UInt8(total), 0) }
        func count(_ key: String) -> Int? {
            guard let raw = tags[key], let n = Int(raw.trimmingCharacters(in: .whitespaces)), (0...12).contains(n) else { return nil }
            return n
        }
        let forward = count("lanes:forward"), backward = count("lanes:backward"), shared = count("lanes:both_ways")
        if let forward, let backward {
            return forward + backward <= total && forward + backward > 0 ? (UInt8(forward), UInt8(backward)) : nil
        }
        let rest = total - (shared ?? 0)
        if forward == nil, backward == nil {
            // The arrows listed lane by lane say how many go that way.
            let f = turnLanes(tags["turn:lanes:forward"])?.count, b = turnLanes(tags["turn:lanes:backward"])?.count
            if let f, let b, f + b <= total { return (UInt8(f), UInt8(b)) }
            if let f, f < rest { return (UInt8(f), UInt8(rest - f)) }
            if let b, b < rest { return (UInt8(rest - b), UInt8(b)) }
        }
        if let forward {
            return forward <= rest && rest > 0 ? (UInt8(forward), UInt8(rest - forward)) : nil
        }
        if let backward {
            return backward <= rest && rest > 0 ? (UInt8(rest - backward), UInt8(backward)) : nil
        }
        guard rest > 0, rest % 2 == 0 else { return nil }
        return (UInt8(rest / 2), UInt8(rest / 2))
    }

    /// "left|through|through;right" as one number per lane: 1 left, 2 straight, 4 right, added together.
    /// A U-turn lane is on the far side from the curb: the left here, the right where cars keep left.
    static func turnLanes(_ raw: String?, keepsLeft: Bool = false) -> [UInt8]? {
        guard let raw, !raw.isEmpty else { return nil }
        var out: [UInt8] = []
        var marked = false
        for lane in raw.split(separator: "|", omittingEmptySubsequences: false) {
            var mask: UInt8 = 0
            for part in lane.split(separator: ";") {
                switch part.trimmingCharacters(in: .whitespaces) {
                case "reverse": mask |= keepsLeft ? 4 : 1
                case "left", "slight_left", "sharp_left": mask |= 1
                case "right", "slight_right", "sharp_right": mask |= 4
                default: mask |= 2
                }
            }
            if mask == 0 { mask = 2 } else if mask != 2 { marked = true }
            out.append(mask)
        }
        // A list with no turn arrows in it says nothing useful.
        return marked && out.count <= 12 ? out : nil
    }

    /// Which sides have parking along the curb: 1 left, 2 right (of the line as drawn).
    static func parkingSides(_ tags: [String: String]) -> UInt8? {
        func parks(_ side: String) -> Bool {
            if let v = tags["parking:\(side)"], v == "lane" || v == "street_side" { return true }
            if let v = tags["parking:lane:\(side)"], v == "parallel" || v == "diagonal" || v == "perpendicular" || v == "marked" { return true }
            return false
        }
        var mask: UInt8 = 0
        if parks("both") { mask = 3 }
        if parks("left") { mask |= 1 }
        if parks("right") { mask |= 2 }
        return mask == 0 ? nil : mask
    }

    /// The name painted on the road: the street name, or the route number for a freeway.
    static func roadName(tags: [String: String], rank: UInt8) -> String? {
        if rank >= 6 { return nil }
        if rank == 0, let ref = tags["ref"]?.split(separator: ";").first {
            let short = ref.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: " ", with: "-")
            if !short.isEmpty && short.count <= 10 { return short }
        }
        guard let raw = tags["name"]?.trimmingCharacters(in: .whitespaces), !raw.isEmpty else { return nil }
        let short = shortName(raw)
        return short.count <= 34 ? short : nil
    }

    /// A street's names abroad: what to paint, the name in the country's own script, a freeway's full
    /// English name beside its number, and the number of an ordinary road.
    static func namesAbroad(_ tags: [String: String], rank: UInt8, land: WorldLand) -> (n: String?, nl: String?, ne: String?, rf: String?) {
        func short(_ s: String?) -> String? {
            guard let s else { return nil }
            let out = shortName(s)
            return out.count <= 44 ? out : nil
        }
        if rank == 6 { return (nil, nil, nil, nil) }
        let name = land.names(tags)
        var number: String?
        if let ref = tags["ref"]?.split(separator: ";").first {
            let r = ref.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: " ", with: "-")
            if !r.isEmpty, r.count <= 10 { number = r }
        }
        if rank == 0 || rank == 7 {
            // A ramp is never painted with a name, at home or here, but a sign can use it.
            let english = name.shown.flatMap { WorldLand.isLatin($0) ? short($0) : nil }
            let local = name.local ?? (english == nil ? name.shown : nil)
            if rank == 7 { return (nil, placeName(local), english, number) }
            if let number { return (number, placeName(local), english, nil) }
        }
        return (short(name.shown) ?? placeName(name.local).flatMap { $0.count <= 44 ? $0 : nil }, placeName(name.local), nil, number)
    }

    /// The tags of a road whose line has been turned around: ahead is behind, left is right, and it is a plain one-way.
    static func turnedAround(_ tags: [String: String]) -> [String: String] {
        let other = ["forward": "backward", "backward": "forward", "left": "right", "right": "left"]
        var out: [String: String] = [:]
        for (key, value) in tags {
            // A destination or a name has no side to turn.
            let parts = key.split(separator: ":", omittingEmptySubsequences: false).map(String.init)
            out[parts.map { other[$0] ?? $0 }.joined(separator: ":")] = value
        }
        out["oneway"] = "yes"
        return out
    }

    // MARK: Railways (abroad only)

    private static func railKind(_ rail: String, tags: [String: String]) -> UInt8? {
        if tags["highspeed"] == "yes" { return 4 }
        switch rail {
        case "rail", "narrow_gauge": return 0
        case "subway": return 1
        case "tram": return 2
        case "monorail", "light_rail": return rail == "monorail" ? 3 : 1
        default: return nil
        }
    }

    /// Track in the open. Each stretch between two points goes to the tile its middle sits in, as roads do.
    private static func addRail(_ pts: [(Double, Double)], kind: String, tags: [String: String], into out: inout [String: WorldTile]) {
        guard WorldLand.at(lat: pts[0].0, lng: pts[0].1) != .home, let k = railKind(kind, tags: tags) else { return }
        if tags["service"] == "yard" || (tags["tunnel"] ?? "no") != "no" || tags["covered"] == "yes" { return }
        let layer = tags["layer"].flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }
        if let layer, layer < 0 { return }
        var bridge: UInt8?
        if (tags["bridge"] ?? "no") != "no" { bridge = UInt8(max(1, min(5, layer ?? 1))) }
        var runKey: String?
        var run: [(Double, Double)] = []
        func flush() {
            if let key = runKey, run.count >= 2, out[key] != nil {
                var kept = out[key]?.rails ?? []
                kept.append(WorldRail(k: k, p: flatten(straightened(run, within: 0.3)), b: bridge))
                out[key]?.rails = kept
            }
            run = []
        }
        for (a, b) in zip(pts, pts.dropFirst()) {
            let key = WorldTiles.key(lat: (a.0 + b.0) / 2, lng: (a.1 + b.1) / 2)
            if key != runKey {
                flush()
                runKey = key
                run = [a]
            }
            run.append(b)
        }
        flush()
    }

    /// True when the point was a station or a level crossing.
    private static func addRailSpot(lat: Double, lng: Double, kind: String, tags: [String: String], into out: inout [String: WorldTile]) -> Bool {
        let land = WorldLand.at(lat: lat, lng: lng)
        guard land != .home else { return false }
        let key = WorldTiles.key(lat: lat, lng: lng)
        switch kind {
        case "level_crossing":
            guard out[key] != nil else { return true }
            let kept = out[key]?.crossings ?? []
            out[key]?.crossings = kept + [Int32((lat * 1e6).rounded()), Int32((lng * 1e6).rounded())]
            return true
        case "station", "halt", "tram_stop":
            let name = land.names(tags)
            guard let shown = placeName(name.shown) else { return true }
            var k: UInt8 = 0
            if kind == "tram_stop" || tags["station"] == "tram" { k = 2 } else if tags["station"] == "subway" || tags["subway"] == "yes" || tags["station"] == "light_rail" { k = 1 } else if tags["station"] == "monorail" || tags["monorail"] == "yes" { k = 3 }
            guard let tile = out[key] else { return true }
            // Lines that share a station are often marked one by one: once per kind and name is enough.
            if tile.stations?.contains(where: { $0.n == shown && $0.k == k }) == true { return true }
            out[key]?.stations = (tile.stations ?? []) + [WorldStation(n: shown, nl: placeName(name.local), k: k, p: [Int32((lat * 1e6).rounded()), Int32((lng * 1e6).rounded())])]
            return true
        default:
            return false
        }
    }

    private static let suffixes: [String: String] = [
        "street": "St", "avenue": "Ave", "boulevard": "Blvd", "drive": "Dr", "lane": "Ln", "road": "Rd",
        "court": "Ct", "place": "Pl", "circle": "Cir", "parkway": "Pkwy", "highway": "Hwy", "terrace": "Ter",
        "trail": "Trl", "freeway": "Fwy", "expressway": "Expy", "square": "Sq", "route": "Rte",
    ]
    private static let compass: [String: String] = [
        "north": "N", "south": "S", "east": "E", "west": "W",
        "northeast": "NE", "northwest": "NW", "southeast": "SE", "southwest": "SW",
    ]

    /// "East Foothill Boulevard" as "E Foothill Blvd", the way street signs and the turn card write it.
    static func shortName(_ name: String) -> String {
        var words = name.split(separator: " ").map(String.init)
        guard words.count >= 2 else { return name }
        // A compass word at either end is a direction; in the middle it is part of the name.
        if words.count >= 3, let c = compass[words[0].lowercased()] { words[0] = c }
        if words.count >= 3, let c = compass[words[words.count - 1].lowercased()] { words[words.count - 1] = c }
        var last = words.count - 1
        if compass.values.contains(words[last]) && last >= 2 { last -= 1 }
        if last >= 1, let s = suffixes[words[last].lowercased()] { words[last] = s }
        return words.joined(separator: " ")
    }

    /// True when the point was a light, a stop sign or a camera (whether or not it landed in a wanted tile).
    @discardableResult
    private static func addSpot(lat: Double, lng: Double, tags: [String: String], into out: inout [String: WorldTile]) -> Bool {
        let isSpot = tags["highway"] == "traffic_signals" || tags["highway"] == "stop"
            || (tags["man_made"] == "surveillance" && tags["surveillance:type"] == "ALPR")
        guard isSpot else { return false }
        let key = WorldTiles.key(lat: lat, lng: lng)
        guard out[key] != nil else { return true }
        var spot = WorldSpot(k: 0, p: [Int32((lat * 1e6).rounded()), Int32((lng * 1e6).rounded())])
        if tags["highway"] == "traffic_signals" {
            spot.k = 0
            spot.d = way(tags["traffic_signals:direction"] ?? tags["direction"])
            let land = WorldLand.at(lat: lat, lng: lng)
            if land != .home {
                let name = land.names(tags)
                spot.n = placeName(name.shown)
                spot.nl = placeName(name.local)
            }
        } else if tags["highway"] == "stop" {
            spot.k = 1
            spot.d = way(tags["direction"])
            if tags["stop"] == "all" { spot.a = true }
        } else if tags["man_made"] == "surveillance", tags["surveillance:type"] == "ALPR" {
            spot.k = 2
            if let raw = tags["camera:direction"] ?? tags["direction"], let deg = Double(raw.trimmingCharacters(in: .whitespaces)),
               deg >= 0, deg <= 360 {
                spot.h = Int16(deg.rounded())
            }
            if let maker = (tags["manufacturer"] ?? tags["brand"] ?? tags["operator"])?.trimmingCharacters(in: .whitespaces),
               !maker.isEmpty, maker.count <= 40 {
                spot.m = maker
            }
        } else {
            return true
        }
        if out[key]?.spots == nil { out[key]?.spots = [] }
        out[key]?.spots?.append(spot)
        return true
    }

    private static func way(_ raw: String?) -> Int8? {
        switch raw {
        case "forward": 1
        case "backward": -1
        default: nil
        }
    }

    private static func areaKind(_ tags: [String: String]) -> UInt8? {
        if tags["natural"] == "water" { return 1 }
        if tags["amenity"] == "parking" {
            if let p = tags["parking"], p == "multi-storey" || p == "underground" { return nil }
            return 2
        }
        // Only the green kinds the world asks for: a named shop's lot or a school's grounds is not a park.
        if let v = tags["leisure"], ["park", "pitch", "golf_course", "playground", "garden"].contains(v) { return 0 }
        if let v = tags["landuse"], ["grass", "recreation_ground", "village_green", "forest", "cemetery"].contains(v) { return 0 }
        if tags["natural"] == "wood" { return 0 }
        // Brush and dry grassland are open ground, not lawn: they are drawn plain, not green.
        if tags["landuse"] == "meadow" { return 3 }
        if let v = tags["natural"], ["scrub", "grassland"].contains(v) { return 3 }
        return nil
    }

    /// The most driveways kept for one tile.
    static let maxDrives = 400
    /// How much of a long ranch road is kept at each end, in meters. The map draws a driveway from
    /// either end, so which one meets the street isn't known, and the middle is out of sight.
    static let driveEnd = 100.0

    /// A driveway. Each piece sits whole in the tile its middle is in.
    private static func addDrive(_ pts: [(Double, Double)], tags: [String: String], into out: inout [String: WorldTile]) {
        if tags["area"] == "yes" || (tags["tunnel"] ?? "no") != "no" || tags["location"] == "underground" { return }
        if let layer = tags["layer"].flatMap({ Int($0.trimmingCharacters(in: .whitespaces)) }), layer < 0 { return }
        var width = 3.4
        if let n = tags["lanes"].flatMap({ Int($0) }), (2...4).contains(n) { width = Double(n) * 3 }
        if let w = meters(tags["width"]), w >= 2, w <= 20 { width = w }
        let pieces: [[(Double, Double)]]
        if let start = clipped(pts, to: driveEnd, ofAtLeast: driveEnd * 2),
           let end = clipped(pts.reversed(), to: driveEnd, ofAtLeast: driveEnd * 2) {
            pieces = [start, end]
        } else {
            pieces = [pts]
        }
        for piece in pieces {
            let line = straightened(piece, within: 0.4)
            let mid = middle(line)
            let key = WorldTiles.key(lat: mid.0, lng: mid.1)
            guard line.count >= 2, let tile = out[key], (tile.drives?.count ?? 0) < maxDrives else { continue }
            out[key]?.drives = (tile.drives ?? []) + [WorldOver(w: Float(width), p: flatten(line))]
        }
    }

    /// The first `length` meters of a line, or nil when the whole line is no longer than `least`.
    private static func clipped(_ pts: [(Double, Double)], to length: Double, ofAtLeast least: Double) -> [(Double, Double)]? {
        let kx = 111_320 * cos(pts[0].0 * .pi / 180)
        func step(_ a: (Double, Double), _ b: (Double, Double)) -> Double {
            let dy = (b.0 - a.0) * 111_320, dx = (b.1 - a.1) * kx
            return (dx * dx + dy * dy).squareRoot()
        }
        guard zip(pts, pts.dropFirst()).reduce(0, { $0 + step($1.0, $1.1) }) > least else { return nil }
        var out = [pts[0]], left = length
        for (a, b) in zip(pts, pts.dropFirst()) {
            let long = step(a, b)
            if long >= left {
                let t = left / max(long, 0.001)
                out.append((a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t))
                break
            }
            left -= long
            out.append(b)
        }
        return out
    }

    /// The line without the points that lie within `off` meters of the straight way past them.
    private static func straightened(_ pts: [(Double, Double)], within off: Double) -> [(Double, Double)] {
        guard pts.count > 2 else { return pts }
        let kx = 111_320 * cos(pts[0].0 * .pi / 180), ky = 111_320.0
        var keep = Set([0, pts.count - 1]), open = [(0, pts.count - 1)]
        while let (a, b) = open.popLast() {
            guard b - a > 1 else { continue }
            let ax = pts[a].1 * kx, ay = pts[a].0 * ky
            let dx = pts[b].1 * kx - ax, dy = pts[b].0 * ky - ay
            let long = (dx * dx + dy * dy).squareRoot()
            var worst = 0.0, at = a
            for i in (a + 1)..<b {
                let x = pts[i].1 * kx - ax, y = pts[i].0 * ky - ay
                let d = long > 0.01 ? abs(x * dy - y * dx) / long : (x * x + y * y).squareRoot()
                if d > worst { worst = d; at = i }
            }
            if worst > off {
                keep.insert(at)
                open.append((a, at))
                open.append((at, b))
            }
        }
        return keep.sorted().map { pts[$0] }
    }

    /// One tree the map marks. A tile keeps at most `maxTrees`.
    private static func addTree(lat: Double, lng: Double, into out: inout [String: WorldTile]) {
        let key = WorldTiles.key(lat: lat, lng: lng)
        guard let tile = out[key], (tile.trees?.count ?? 0) < maxTrees * 2 else { return }
        out[key]?.trees = (tile.trees ?? []) + [Int32((lat * 1e6).rounded()), Int32((lng * 1e6).rounded())]
    }

    /// A row of trees drawn as a line: one tree about every 9 meters along it.
    private static func addTreeRow(_ pts: [(Double, Double)], into out: inout [String: WorldTile]) {
        var carried = 0.0
        addTree(lat: pts[0].0, lng: pts[0].1, into: &out)
        for i in 0..<(pts.count - 1) {
            let a = pts[i], b = pts[i + 1]
            let dy = (b.0 - a.0) * 111_320, dx = (b.1 - a.1) * 111_320 * cos(a.0 * .pi / 180)
            let length = (dx * dx + dy * dy).squareRoot()
            guard length > 0.01 else { continue }
            var at = 9 - carried
            while at <= length {
                let t = at / length
                addTree(lat: a.0 + (b.0 - a.0) * t, lng: a.1 + (b.1 - a.1) * t, into: &out)
                at += 9
            }
            carried = (carried + length).truncatingRemainder(dividingBy: 9)
        }
    }

    /// A foot or bike bridge, kept whole in the tile its middle sits in.
    private static func addOver(_ pts: [(Double, Double)], tags: [String: String], into out: inout [String: WorldTile]) {
        guard let b = tags["bridge"], b != "no", pts.count >= 2 else { return }
        let mid = pts[pts.count / 2]
        let key = WorldTiles.key(lat: mid.0, lng: mid.1)
        guard let tile = out[key] else { return }
        let width = min(8, max(2, meters(tags["width"]) ?? 3.5))
        out[key]?.overs = (tile.overs ?? []) + [WorldOver(w: Float(width), p: flatten(pts))]
    }

    private static func addArea(_ pts: [(Double, Double)], kind: UInt8, tags: [String: String], into out: inout [String: WorldTile]) {
        guard let ring = ring(pts) else { return }
        let key = centroidKey(ring)
        guard out[key] != nil else { return }
        var area = WorldArea(k: kind, p: flatten(ring))
        let name = WorldLand.at(lat: ring[0].0, lng: ring[0].1).names(tags)
        area.n = placeName(name.shown)
        area.nl = placeName(name.local)
        out[key]?.areas.append(area)
    }
}
