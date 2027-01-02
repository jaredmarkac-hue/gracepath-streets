import Foundation

// World view: the data behind the modeled 3D world the car drives through.
//
// Streets, building outlines and heights come from OpenStreetMap. The phone asks
// for them in small map squares (about 500 m), keeps each square on disk, and
// turns it into 3D shapes when the car gets close.

/// A building outline. `p` is lat/lng × 1e6, flattened, with no repeated closing point.
struct WorldBuilding: Codable, Sendable {
    /// Height in meters: from the map when it has one, otherwise a guess from the building type.
    var h: Float
    /// 0 home, 1 shop or office, 2 industrial, 3 civic, 4 small outbuilding, 5 other.
    var k: UInt8
    var p: [Int32]
    /// The map's own word for the building, finer than `k`: 1 house, 2 apartments, 3 shop,
    /// 4 office, 5 warehouse or factory, 6 school, 7 church, 8 hospital, 9 garage or shed,
    /// 10 hotel, 11 a roof on posts (gas station canopy, carport), 12 a parking structure.
    /// nil when the map only says "building".
    var t: UInt8? = nil
    /// Roof shape, when the map gives one: 1 flat, 2 gabled, 3 hipped, 4 pyramid, 5 one slope.
    var r: UInt8? = nil
    /// Where the height came from: 2 the map's own height, 1 its floor count. nil when it is a typical height for the kind.
    var hs: UInt8? = nil
}

/// A named place: a business, a gas station, a school. `p` is lat, lng × 1e6.
struct WorldPlace: Codable, Sendable {
    var n: String
    /// 0 gas, 1 food, 2 coffee, 3 groceries, 4 shop, 5 lodging, 6 health, 7 school,
    /// 8 worship, 9 bank, 10 civic, 11 fun, 12 charging, 13 other.
    var k: UInt8
    var p: [Int32]
    /// Street address, when the map has one.
    var a: String? = nil
    /// Outside the United States only: the name in the country's own script, when `n` is in English letters.
    var nl: String? = nil
}

/// A piece of road centerline. `p` is lat/lng × 1e6, flattened.
/// Everything optional is nil when the map doesn't say, and is never guessed.
struct WorldRoad: Codable, Sendable {
    /// 0 freeway, 1 trunk, 2 primary, 3 secondary, 4 tertiary, 5 residential, 6 service, 7 ramp.
    var c: UInt8
    /// Paved width in meters.
    var w: Float
    /// Lanes across the whole road: the map's own count when `lt` is true, otherwise a typical number used only to size the road.
    var l: UInt8
    /// True for one-way roads (each side of a divided road is one).
    var o: Bool
    var p: [Int32]
    /// Street name, shortened the way signs do ("Victoria Park Ln").
    var n: String? = nil
    /// True when the lane count comes from the map itself.
    var lt: Bool? = nil
    /// Lanes going the way the line is drawn, and lanes coming back, when the map has a lane count.
    var lf: UInt8? = nil
    var lb: UInt8? = nil
    /// What each lane is for, left to right, going the way the line is drawn (`tf`) and
    /// coming back (`tb`). One number per lane: 1 left, 2 straight, 4 right, added together.
    var tf: [UInt8]? = nil
    var tb: [UInt8]? = nil
    /// Street parking: 1 on the left of the line as drawn, 2 on the right, 3 both.
    var pk: UInt8? = nil
    /// Set when this piece is a bridge or overpass: how many levels up it runs (1 for most).
    var b: UInt8? = nil
    /// False when the map says there is no sidewalk. nil when it doesn't say.
    var sw: Bool? = nil
    /// The speed limit in miles an hour, only when the map gives one in miles an hour.
    var ms: UInt8? = nil
    /// A freeway ramp's exit number and where its sign says it leads ("Haven Ave"),
    /// each only when the map has it, and only on the ramp's first piece.
    var e: String? = nil
    var d: String? = nil
    /// Bike lanes on the left and on the right of the line as drawn, when the map marks them:
    /// 1 painted, 2 with a striped buffer, 3 behind a curb or posts, 4 a lane shared with cars.
    /// Street packs made before Dec 29, 2026 don't have them.
    var kl: UInt8? = nil
    var kr: UInt8? = nil

    // Outside the United States only. Nil at home, where nothing about a road is different.

    /// The speed limit in kilometers an hour. `ms` stays empty there, so neither is ever taken for the other.
    var mk: UInt8? = nil
    /// The name in the country's own script, when `n` is in English letters or is a route number.
    var nl: String? = nil
    /// A freeway's or a ramp's full English name; `n` holds its number ("C1"), as the signs do.
    var ne: String? = nil
    /// The route number of an ordinary road ("246").
    var rf: String? = nil
    /// Where a ramp leads, in the country's own script.
    var dl: String? = nil
}

/// Something standing at one spot. `p` is lat, lng × 1e6.
struct WorldSpot: Codable, Sendable {
    /// 0 traffic light, 1 stop sign, 2 license plate camera.
    var k: UInt8
    var p: [Int32]
    /// Which traffic it is for, when the map says: 1 the way the road is drawn, -1 the other way.
    var d: Int8? = nil
    /// True for a stop sign marked as all-way.
    var a: Bool? = nil
    /// Compass heading a camera points, when the map has one.
    var h: Int16? = nil
    /// Who makes or runs a camera, when the map says.
    var m: String? = nil
    /// Outside the United States only: the name of the crossing a traffic light stands at, in English
    /// letters when the map has them, and in the country's own script. Japan hangs it beside the light.
    var n: String? = nil
    var nl: String? = nil
}

/// A flat patch of ground. `k`: 0 park or grass, 1 water, 2 parking lot, 3 open ground (brush, dry grassland).
struct WorldArea: Codable, Sendable {
    var k: UInt8
    var p: [Int32]
    /// The park's or lake's name, when the map has one.
    var n: String? = nil
    /// Outside the United States only: the name in the country's own script, when `n` is in English letters.
    var nl: String? = nil
}

/// Something that crosses over the roads without carrying cars: a foot or bike bridge.
/// `p` is its line, lat/lng × 1e6, flattened.
struct WorldOver: Codable, Sendable {
    /// Width in meters.
    var w: Float
    var p: [Int32]
}

/// Outside the United States only: a piece of railway in the open. Tracks are drawn one by one, as the
/// map has them. Track in a tunnel is left out. `p` is its line, lat/lng × 1e6, flattened.
struct WorldRail: Codable, Sendable {
    /// 0 train, 1 subway running above ground, 2 tram, 3 monorail or guided train, 4 high speed train.
    var k: UInt8
    var p: [Int32]
    /// Set on a bridge or an elevated line: how many levels up it runs.
    var b: UInt8? = nil
}

/// Outside the United States only: a train, subway or tram station. `p` is lat, lng × 1e6.
struct WorldStation: Codable, Sendable {
    /// The name in English letters when the map has one, and in the country's own script.
    var n: String
    var nl: String? = nil
    /// 0 train, 1 subway, 2 tram stop, 3 monorail or guided train.
    var k: UInt8
    var p: [Int32]
}

struct WorldTile: Codable, Sendable {
    var buildings: [WorldBuilding] = []
    var roads: [WorldRoad] = []
    var areas: [WorldArea] = []
    var spots: [WorldSpot]? = nil
    var places: [WorldPlace]? = nil
    /// Trees the map marks one by one or in rows: lat, lng × 1e6, flattened. Nil where it marks none.
    var trees: [Int32]? = nil
    /// Foot and bike bridges.
    var overs: [WorldOver]? = nil
    /// Roads the map marks as tunnels, never guessed. They are kept apart from
    /// `roads` so a build of the app from before tunnels reads the same streets it always did.
    var tunnels: [WorldRoad]? = nil
    /// Driveways the map marks, each a width and a line. They are kept apart from `roads`, so
    /// nothing that reads the streets takes one for a street: a route search, the lane the car
    /// is in, a likely stop sign. Nil in street packs made before Dec 29, 2026.
    var drives: [WorldOver]? = nil
    /// Outside the United States only, each nil where there is none: railways in the open,
    /// stations, and the spots where a railway crosses a street on the level (lat, lng × 1e6, flattened).
    var rails: [WorldRail]? = nil
    var stations: [WorldStation]? = nil
    var crossings: [Int32]? = nil
}

/// The grid the world is downloaded in.
enum WorldTiles {
    /// Tile size in degrees: about 555 m north-south and 460 m east-west in Southern California.
    static let deg = 0.005

    static func index(lat: Double, lng: Double) -> (Int, Int) {
        (Int((lat / deg).rounded(.down)), Int((lng / deg).rounded(.down)))
    }

    static func key(lat: Double, lng: Double) -> String {
        let (a, b) = index(lat: lat, lng: lng)
        return "\(a)_\(b)"
    }

    static func indices(_ key: String) -> (Int, Int)? {
        let parts = key.split(separator: "_")
        guard parts.count == 2, let a = Int(parts[0]), let b = Int(parts[1]) else { return nil }
        return (a, b)
    }

    static func bounds(_ key: String) -> (s: Double, w: Double, n: Double, e: Double)? {
        guard let (a, b) = indices(key) else { return nil }
        let s = Double(a) * deg, w = Double(b) * deg
        return (s, w, s + deg, w + deg)
    }

    static func center(_ key: String) -> (lat: Double, lng: Double)? {
        guard let b = bounds(key) else { return nil }
        return ((b.s + b.n) / 2, (b.w + b.e) / 2)
    }

    /// Every tile that touches a square of `radius` meters around the point, nearest first.
    static func keys(aroundLat lat: Double, lng: Double, radius: Double) -> [String] {
        let dLat = radius / 111_320
        let dLng = radius / (111_320 * max(0.2, cos(lat * .pi / 180)))
        let (a0, b0) = index(lat: lat - dLat, lng: lng - dLng)
        let (a1, b1) = index(lat: lat + dLat, lng: lng + dLng)
        guard a1 >= a0, b1 >= b0, (a1 - a0) < 12, (b1 - b0) < 12 else { return [key(lat: lat, lng: lng)] }
        var out: [(String, Double)] = []
        for a in a0...a1 {
            for b in b0...b1 {
                let cLat = (Double(a) + 0.5) * deg, cLng = (Double(b) + 0.5) * deg
                let dy = (cLat - lat) * 111_320
                let dx = (cLng - lng) * 111_320 * cos(lat * .pi / 180)
                out.append(("\(a)_\(b)", dx * dx + dy * dy))
            }
        }
        out.sort { $0.1 < $1.1 }
        return out.map { $0.0 }
    }
}

/// Turns map coordinates into meters on a flat stage centered on `lat0`/`lng0`:
/// x runs east, z runs south (so north is -z, the way SceneKit's camera faces).
/// It is a Mercator projection scaled to true meters at the center, so angles and
/// compass headings stay exact everywhere on the stage.
struct WorldProjection: Sendable, Equatable {
    let lat0: Double
    let lng0: Double
    private let cosLat0: Double
    private let mercY0: Double

    static let earthRadius = 6_378_137.0

    init(lat: Double, lng: Double) {
        lat0 = lat
        lng0 = lng
        cosLat0 = cos(lat * .pi / 180)
        mercY0 = WorldProjection.mercatorY(lat)
    }

    private static func mercatorY(_ lat: Double) -> Double {
        let phi = max(-85, min(85, lat)) * .pi / 180
        return earthRadius * log(tan(.pi / 4 + phi / 2))
    }

    func point(lat: Double, lng: Double) -> SIMD2<Float> {
        let x = WorldProjection.earthRadius * (lng - lng0) * .pi / 180 * cosLat0
        let z = -(WorldProjection.mercatorY(lat) - mercY0) * cosLat0
        return SIMD2<Float>(Float(x), Float(z))
    }

    /// The map coordinate of a point on the stage.
    func coordinate(_ p: SIMD2<Float>) -> (lat: Double, lng: Double) {
        let lng = lng0 + Double(p.x) / (WorldProjection.earthRadius * max(0.01, cosLat0)) * 180 / .pi
        let y = mercY0 - Double(p.y) / max(0.01, cosLat0)
        let lat = (2 * atan(exp(y / WorldProjection.earthRadius)) - .pi / 2) * 180 / .pi
        return (lat, lng)
    }

    /// Points stored as lat/lng × 1e6, flattened.
    func points(_ flat: [Int32]) -> [SIMD2<Float>] {
        var out: [SIMD2<Float>] = []
        out.reserveCapacity(flat.count / 2)
        var i = 0
        while i + 1 < flat.count {
            out.append(point(lat: Double(flat[i]) / 1e6, lng: Double(flat[i + 1]) / 1e6))
            i += 2
        }
        return out
    }
}
