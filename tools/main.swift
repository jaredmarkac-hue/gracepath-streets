import Foundation

// Turns the blocks cut by convert.py into World view tiles with the app's own reader
// (WorldParser), and writes one line per tile: its key, a tab, and the tile as the app saves it.
// A tile with nothing in it gets its key and an empty rest, so the app knows it is empty land.

let arguments = CommandLine.arguments
guard arguments.count >= 3 else {
    print("usage: packtool <blocks folder> <tiles.tsv>")
    exit(2)
}
let folder = URL(fileURLWithPath: arguments[1], isDirectory: true)
let outPath = arguments[2]

guard let rangeText = try? String(contentsOf: folder.appendingPathComponent("range.txt"), encoding: .utf8) else {
    print("no range.txt in \(folder.path)")
    exit(1)
}
let range = rangeText.split(whereSeparator: { $0 == " " || $0 == "\n" }).compactMap { Int($0) }
guard range.count == 4 else {
    print("range.txt should hold four whole numbers")
    exit(1)
}
let aMin = range[0], aMax = range[1], bMin = range[2], bMax = range[3]

FileManager.default.createFile(atPath: outPath, contents: nil)
guard let out = FileHandle(forWritingAtPath: outPath) else {
    print("can't write \(outPath)")
    exit(1)
}

let names = ((try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? [])
    .filter { $0.hasSuffix(".json") }
    .sorted()
let encoder = JSONEncoder()
var total = 0
var empty = 0
var failed = 0
var roads = 0
var buildings = 0
var places = 0
var trees = 0
var footBridges = 0
var tunnels = 0
var bikeRoads = 0
var drives = 0
var parkingStructures = 0
var rails = 0
var stations = 0
var crossings = 0
var limitsAbroad = 0

for name in names {
    // "a_b_n.json": the block's south-west tile, and how many tiles it spans each way.
    let parts = name.dropLast(5).split(separator: "_")
    guard parts.count == 3, let a0 = Int(parts[0]), let b0 = Int(parts[1]), let n = Int(parts[2]) else { continue }
    var keys: [String] = []
    for a in a0..<(a0 + n) where a >= aMin && a <= aMax {
        for b in b0..<(b0 + n) where b >= bMin && b <= bMax {
            keys.append("\(a)_\(b)")
        }
    }
    if keys.isEmpty { continue }
    guard let data = try? Data(contentsOf: folder.appendingPathComponent(name)),
          let tiles = WorldParser.parse(data, tiles: keys) else {
        failed += keys.count
        print("could not read block \(name)")
        continue
    }
    var lines = Data()
    for key in keys {
        guard let tile = tiles[key] else { continue }
        total += 1
        let spots = tile.spots ?? []
        let named = tile.places ?? []
        let extras = (tile.trees ?? []).count + (tile.overs ?? []).count + (tile.tunnels ?? []).count + (tile.drives ?? []).count
            + (tile.rails ?? []).count + (tile.stations ?? []).count + (tile.crossings ?? []).count
        if tile.buildings.isEmpty && tile.roads.isEmpty && tile.areas.isEmpty && spots.isEmpty && named.isEmpty && extras == 0 {
            empty += 1
            lines.append(Data("\(key)\t\n".utf8))
            continue
        }
        guard let json = try? encoder.encode(tile) else {
            failed += 1
            continue
        }
        roads += tile.roads.count
        trees += (tile.trees ?? []).count / 2
        footBridges += (tile.overs ?? []).count
        tunnels += (tile.tunnels ?? []).count
        buildings += tile.buildings.count
        bikeRoads += tile.roads.filter { $0.kl != nil || $0.kr != nil }.count
        drives += (tile.drives ?? []).count
        parkingStructures += tile.buildings.filter { $0.t == 12 }.count
        places += named.count
        rails += (tile.rails ?? []).count
        stations += (tile.stations ?? []).count
        crossings += (tile.crossings ?? []).count / 2
        limitsAbroad += tile.roads.filter { $0.mk != nil }.count
        lines.append(Data("\(key)\t".utf8))
        lines.append(json)
        lines.append(Data("\n".utf8))
    }
    out.write(lines)
}
out.closeFile()
print("tiles \(total), empty \(empty), failed \(failed), blocks \(names.count), road pieces \(roads), buildings \(buildings), named places \(places)")
print("trees \(trees), foot and trail bridges \(footBridges), tunnel pieces \(tunnels)")
print("road pieces with a bike lane \(bikeRoads), driveways \(drives), parking structures \(parkingStructures)")
if rails + stations + crossings + limitsAbroad > 0 {
    print("railway pieces \(rails), stations \(stations), level crossings \(crossings), road pieces with a limit in km/h \(limitsAbroad)")
}
if total == 0 { exit(1) }
