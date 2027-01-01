import Speech
import AVFoundation
@main struct A { static func main() async throws {
  let args = CommandLine.arguments
  if args.count < 2 {
    print("installed", await SpeechTranscriber.installedLocales.map{$0.identifier})
    print("dictation installed", await DictationTranscriber.installedLocales.map{$0.identifier})
    print("available", SpeechTranscriber.isAvailable); return }
  for p in args.dropFirst() {
    let t = SpeechTranscriber(locale: Locale(identifier:"en-US"), transcriptionOptions: [], reportingOptions: [.alternativeTranscriptions], attributeOptions: [.audioTimeRange,.transcriptionConfidence])
    let an = SpeechAnalyzer(modules:[t])
    let f = try AVAudioFile(forReading: URL(fileURLWithPath:p))
    let r = Task { () -> String in var s=""; for try await x in t.results { s += String(x.text.characters)
        for a in x.alternatives.dropFirst() { FileHandle.standardError.write(Data(("ALT "+String(a.characters)+"\n").utf8)) } }; return s }
    if let e = try await an.analyzeSequence(from:f) { try await an.finalizeAndFinish(through:e) } else { await an.cancelAndFinishNow() }
    let s = (try? await r.value) ?? ""
    try s.write(toFile: p+".apple.txt", atomically:true, encoding:.utf8)
  } } }
