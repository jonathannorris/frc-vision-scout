// Read a PDF on the Mac with macOS's own PDF engine (PDFKit): nothing to install.
//   swiftc -O experiments/synthetic/pdf_read.swift -o /tmp/pdf_read     (once; or run with: swift experiments/synthetic/pdf_read.swift ...)
//   pdf_read text <pdf> <regex>                      pages whose text matches, with the matching lines
//   pdf_read render <pdf> <page, from 1> <out.png> [pixels wide, default 2400]
import Foundation
import PDFKit
import AppKit
let a = CommandLine.arguments
guard a.count >= 4, let doc = PDFDocument(url: URL(fileURLWithPath: a[2])) else { print("usage or unreadable file"); exit(1) }
if a[1] == "text" {
    let rx = try! NSRegularExpression(pattern: a[3], options: [.caseInsensitive])
    print("pages", doc.pageCount)
    for i in 0..<doc.pageCount {
        guard let s = doc.page(at: i)?.string else { continue }
        var hits: [String] = []
        for line in s.components(separatedBy: .newlines) {
            if rx.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)) != nil { hits.append(String(line.prefix(140))) }
        }
        if !hits.isEmpty { print("page \(i + 1) [\(s.count) chars]: " + hits.prefix(8).joined(separator: " | ")) }
    }
} else {
    let n = Int(a[3])! - 1
    guard let page = doc.page(at: n) else { print("no such page"); exit(1) }
    let box = page.bounds(for: .mediaBox)
    let w = a.count > 5 ? CGFloat(Double(a[5])!) : 2400
    let scale = w / box.width
    let size = NSSize(width: w, height: box.height * scale)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width), pixelsHigh: Int(size.height), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let ctx = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = ctx
    ctx.cgContext.setFillColor(NSColor.white.cgColor); ctx.cgContext.fill(CGRect(origin: .zero, size: size))
    ctx.cgContext.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: ctx.cgContext)
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[4]))
    print("page \(n + 1) \(Int(box.width))x\(Int(box.height)) pt -> \(a[4]) \(Int(size.width))x\(Int(size.height))")
}
