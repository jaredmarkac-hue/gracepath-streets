import Foundation

// Reads tiles the way a copy of the app from before trees, trail bridges and tunnels does, to
// prove a new build of the packs still opens there. WorldModels.swift beside this file is that
// older copy's own, kept as it was on December 25, 2026.
// Input: one tile per line on standard input, its key, a tab, and the tile as the app saves it.

/// What a route search reads from a tile.
struct OldStreetRoad: Decodable {
    let c: UInt8
    let o: Bool
    let p: [Int32]
}

struct OldStreetTile: Decodable {
    let roads: [OldStreetRoad]?
    let spots: [WorldSpot]?
}

let decoder = JSONDecoder()
var read = 0
var failed = 0
var roads = 0
var buildings = 0
var firstBad: [String] = []

while let line = readLine(strippingNewline: true) {
    guard let tab = line.firstIndex(of: "\t") else { continue }
    let rest = line[line.index(after: tab)...]
    // Empty land: the app never opens these.
    if rest.isEmpty { continue }
    let body = Data(rest.utf8)
    read += 1
    guard let tile = try? decoder.decode(WorldTile.self, from: body),
          (try? decoder.decode(OldStreetTile.self, from: body)) != nil else {
        failed += 1
        if firstBad.count < 10 { firstBad.append(String(line[..<tab])) }
        continue
    }
    roads += tile.roads.count
    buildings += tile.buildings.count
}

print("an older copy of the app read \(read - failed) of \(read) tiles: road pieces \(roads), buildings \(buildings)")
if failed > 0 {
    print("it could not read: \(firstBad.joined(separator: " "))")
    exit(1)
}
if read == 0 { exit(1) }
