use std::env;
use std::fs::File;
use std::io::{BufReader, Read};
use std::path::{Path, PathBuf};
use std::time::Instant;

use serde_json::{json, Value};
use tinyasr::lid::{Mode, Model as LidModel};
use tinyasr::{Models, Transcription};

const SAMPLE_RATE: usize = 16_000;

#[derive(Debug)]
struct Args {
    mode: String,
    pcm: Option<PathBuf>,
    model: Option<PathBuf>,
    vad: Option<PathBuf>,
    para: Option<PathBuf>,
    tinylid: Option<PathBuf>,
    lang: String,
    candidates: Option<String>,
    beam: usize,
    threads: usize,
    context_title: String,
    context_description: String,
    context_caption: String,
    context_score: f32,
    hotwords: String,
    total_duration: Option<f32>,
}

impl Default for Args {
    fn default() -> Self {
        Self {
            mode: "transcribe".to_string(),
            pcm: None,
            model: None,
            vad: None,
            para: None,
            tinylid: None,
            lang: "auto".to_string(),
            candidates: None,
            beam: 4,
            threads: 0,
            context_title: String::new(),
            context_description: String::new(),
            context_caption: String::new(),
            context_score: 1.5,
            hotwords: String::new(),
            total_duration: None,
        }
    }
}

fn emit(value: Value) {
    println!("{value}");
}

fn fail(message: &str) -> ! {
    emit(json!({"type": "error", "message": message}));
    eprintln!("error: {message}");
    std::process::exit(2);
}

fn usage() -> &'static str {
    "tinyasr-cli: JSON-lines speech recognition wrapper for tinyasr\n\
\n\
Usage: tinyasr-cli --pcm <raw-f32le-16k-mono> [options]\n\
\n\
Modes:\n\
  --mode transcribe            Transcribe raw PCM (default)\n\
  --mode detect                Detect spoken language only\n\
\n\
Files (all uncompressed):\n\
  --pcm <path>                 Raw mono float32 little-endian 16 kHz PCM\n\
  --model <path.tzf>           TinyASR language pack\n\
  --vad <silero_vad.onnx>      Silero VAD model\n\
  --para <tinypar.tpar>        Optional paragraph model\n\
  --tinylid <tinylid.bin>      Spoken language identifier\n\
\n\
Options:\n\
  --lang <code|auto>           Language code, or auto via tinylid (default auto)\n\
  --candidates <a,b,c>         Candidate languages for detection\n\
  --beam <n>                   Beam width, 1-8 (default 4)\n\
  --threads <n>                CPU threads (default: available, capped at 8)\n\
  --context-title <text>       Context biasing: title/chat name\n\
  --context-description <text> Context biasing: description/bio\n\
  --context-caption <text>     Context biasing: caption\n\
  --context-score <f>          Context bias score (default 1.5)\n\
  --hotwords <a,b,c>           Comma-separated hotwords/phrases\n\
  --total-duration <seconds>   Real audio duration for progress reporting\n\
  -h, --help                   Show this help\n\
  --version                    Show version\n"
}

fn parse_args() -> Result<Args, String> {
    let mut args = Args::default();
    let mut it = env::args().skip(1).peekable();
    while let Some(arg) = it.next() {
        let (key, inline_val) = match arg.split_once('=') {
            Some((k, v)) if k.starts_with("--") => (k.to_string(), Some(v.to_string())),
            _ => (arg, None),
        };
        let mut take = |name: &str| -> Result<String, String> {
            if let Some(v) = inline_val.clone() {
                Ok(v)
            } else {
                it.next().ok_or_else(|| format!("missing value for {name}"))
            }
        };
        match key.as_str() {
            "-h" | "--help" => {
                print!("{}", usage());
                std::process::exit(0);
            }
            "--version" => {
                println!("tinyasr-cli 0.1.0 (tinyasr library v{})", tinyasr::version());
                std::process::exit(0);
            }
            "--mode" => args.mode = take("--mode")?,
            "--pcm" => args.pcm = Some(PathBuf::from(take("--pcm")?)),
            "--model" => args.model = Some(PathBuf::from(take("--model")?)),
            "--vad" => args.vad = Some(PathBuf::from(take("--vad")?)),
            "--para" => args.para = Some(PathBuf::from(take("--para")?)),
            "--tinylid" => args.tinylid = Some(PathBuf::from(take("--tinylid")?)),
            "--lang" => args.lang = take("--lang")?,
            "--candidates" => args.candidates = Some(take("--candidates")?),
            "--beam" => {
                args.beam = take("--beam")?.parse().map_err(|_| "invalid --beam".to_string())?
            }
            "--threads" => {
                args.threads = take("--threads")?.parse().map_err(|_| "invalid --threads".to_string())?
            }
            "--context-title" => args.context_title = take("--context-title")?,
            "--context-description" => args.context_description = take("--context-description")?,
            "--context-caption" => args.context_caption = take("--context-caption")?,
            "--context-score" => {
                args.context_score = take("--context-score")?
                    .parse()
                    .map_err(|_| "invalid --context-score".to_string())?
            }
            "--hotwords" => args.hotwords = take("--hotwords")?,
            "--total-duration" => {
                args.total_duration = Some(
                    take("--total-duration")?
                        .parse()
                        .map_err(|_| "invalid --total-duration".to_string())?,
                )
            }
            other => return Err(format!("unknown argument: {other}")),
        }
    }
    Ok(args)
}

fn read_some(reader: &mut impl Read, buf: &mut [u8]) -> std::io::Result<usize> {
    let mut filled = 0;
    while filled < buf.len() {
        match reader.read(&mut buf[filled..])? {
            0 => break,
            n => filled += n,
        }
    }
    Ok(filled)
}

fn bytes_to_f32(bytes: &[u8]) -> Vec<f32> {
    let usable = bytes.len() - (bytes.len() % 4);
    bytes[..usable]
        .chunks_exact(4)
        .map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]]))
        .collect()
}

fn read_pcm_prefix(path: &Path, max_samples: usize) -> Result<Vec<f32>, String> {
    let file = File::open(path).map_err(|e| format!("open pcm: {e}"))?;
    let mut reader = BufReader::new(file);
    let mut bytes = vec![0u8; max_samples.saturating_mul(4)];
    let mut filled = 0;
    while filled < bytes.len() {
        match reader.read(&mut bytes[filled..]) {
            Ok(0) => break,
            Ok(n) => filled += n,
            Err(e) => return Err(format!("read pcm: {e}")),
        }
    }
    Ok(bytes_to_f32(&bytes[..filled]))
}

fn default_threads() -> usize {
    std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(1)
        .clamp(1, 8)
}

fn resolve_threads(requested: usize) -> usize {
    if requested == 0 {
        default_threads()
    } else {
        requested.clamp(1, 64)
    }
}

fn detect_language(
    args: &Args,
    prefix: &[f32],
    candidates: Option<&str>,
    threads: usize,
) -> Result<(Option<(String, f32)>, Vec<(String, f32)>), String> {
    let path = args
        .tinylid
        .as_ref()
        .ok_or_else(|| "--tinylid is required for language detection".to_string())?;
    let bytes = std::fs::read(path).map_err(|e| format!("read tinylid: {e}"))?;
    let mut lid = LidModel::from_bytes(&bytes).map_err(|e| format!("tinylid: {e}"))?;
    if let Some(vad_path) = &args.vad {
        let vad_bytes = std::fs::read(vad_path).map_err(|e| format!("read vad: {e}"))?;
        lid.set_vad(&vad_bytes).map_err(|e| format!("tinylid vad: {e}"))?;
    }
    lid.set_threads(threads);

    let probs = lid.predict(prefix, Mode::Fast);
    let top = lid
        .top(&probs, 6)
        .into_iter()
        .map(|(lang, p)| (lang.to_string(), p))
        .collect();
    let cands: Vec<&str> = candidates
        .map(|s| s.split(',').map(str::trim).filter(|x| !x.is_empty()).collect())
        .unwrap_or_default();
    let detected = if cands.is_empty() {
        None
    } else {
        lid.detect(prefix, &cands)
    };
    Ok((detected, top))
}

fn round3(value: f32) -> f64 {
    (value as f64 * 1000.0).round() / 1000.0
}

fn emit_piece(words: Vec<tinyasr::Word>) {
    let items: Vec<Value> = words
        .into_iter()
        .map(|w| {
            json!({
                "text": w.text,
                "start": round3(w.start),
                "end": round3(w.end),
                "join": w.join,
            })
        })
        .collect();
    if !items.is_empty() {
        emit(json!({"type": "piece", "words": items}));
    }
}

fn drain(tr: &mut Transcription<'_>) {
    while let Some(words) = tr.next() {
        emit_piece(words);
    }
}

fn run_detect(args: &Args) -> Result<(), String> {
    let pcm = args.pcm.as_ref().ok_or("--pcm is required")?;
    let threads = resolve_threads(args.threads);
    let prefix = read_pcm_prefix(pcm, SAMPLE_RATE * 30)?;
    let (detected, top) = detect_language(args, &prefix, args.candidates.as_deref(), threads)?;
    let (language, probability) = match &detected {
        Some((lang, p)) => (Some(lang.clone()), *p),
        None => top
            .first()
            .map(|(lang, p)| (Some(lang.clone()), *p))
            .unwrap_or((None, 0.0)),
    };
    let top_json: Vec<Value> = top
        .iter()
        .map(|(lang, p)| json!({"language": lang, "probability": p}))
        .collect();
    emit(json!({
        "type": "detect",
        "language": language,
        "probability": probability,
        "top": top_json,
    }));
    Ok(())
}

fn run_transcribe(args: &Args) -> Result<(), String> {
    let pcm_path = args.pcm.as_ref().ok_or("--pcm is required")?;
    let model_path = args.model.as_ref().ok_or("--model is required")?;
    let vad_path = args.vad.as_ref().ok_or("--vad is required")?;
    let threads = resolve_threads(args.threads);
    let beam = args.beam.clamp(1, 8);

    let mut models =
        Models::load_file(model_path, vad_path).map_err(|e| format!("load model: {e}"))?;
    if let Some(para) = &args.para {
        models
            .set_para_file(Some(para.as_path()))
            .map_err(|e| format!("load paragraph model: {e}"))?;
    }
    models.set_threads(threads);

    let model_langs = models.langs();
    let model_lang_owned: Vec<String> = model_langs.iter().map(|s| s.to_string()).collect();

    let mut warning: Option<String> = None;
    let mut detected_json: Option<Value> = None;
    let language = if args.lang.eq_ignore_ascii_case("auto") {
        let prefix = read_pcm_prefix(pcm_path, SAMPLE_RATE * 30)?;
        let cands = model_lang_owned.join(",");
        let (detected, top) = detect_language(args, &prefix, Some(&cands), threads)?;
        let top_json: Vec<Value> = top
            .iter()
            .map(|(lang, p)| json!({"language": lang, "probability": p}))
            .collect();
        let (lang, p) = match detected {
            Some((lang, p)) => (lang, p),
            None => {
                warning = Some("no speech detected; using the model's first language".to_string());
                (model_lang_owned[0].clone(), 0.0)
            }
        };
        detected_json = Some(json!({"language": lang, "probability": p, "top": top_json}));
        lang
    } else {
        args.lang.clone()
    };

    let mut tr =
        Transcription::new(&models, &language, beam).map_err(|e| format!("start: {e}"))?;

    let mut sources: Vec<(&str, f32)> = Vec::new();
    if !args.context_title.trim().is_empty() {
        sources.push((args.context_title.as_str(), 2.0));
    }
    if !args.context_description.trim().is_empty() {
        sources.push((args.context_description.as_str(), 1.0));
    }
    if !args.context_caption.trim().is_empty() {
        sources.push((args.context_caption.as_str(), 1.3));
    }
    let phrases: Vec<&str> = args
        .hotwords
        .split(',')
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .collect();
    if !phrases.is_empty() {
        tr.set_context_phrases(&phrases, args.context_score);
    } else if !sources.is_empty() {
        tr.set_context(&sources, args.context_score);
    }

    let file_len = std::fs::metadata(pcm_path)
        .map_err(|e| format!("pcm metadata: {e}"))?
        .len();
    let duration = args
        .total_duration
        .unwrap_or(file_len as f32 / (SAMPLE_RATE as f32 * 4.0));

    emit(json!({
        "type": "start",
        "language": tr.lang(),
        "auto": args.lang.eq_ignore_ascii_case("auto"),
        "beam": beam,
        "threads": threads,
        "duration": duration,
        "model_languages": model_lang_owned,
        "detected": detected_json,
        "warning": warning,
    }));

    let started = Instant::now();
    let file = File::open(pcm_path).map_err(|e| format!("open pcm: {e}"))?;
    let mut reader = BufReader::new(file);
    let mut buf = vec![0u8; SAMPLE_RATE * 4];
    let mut last_position = -1.0f32;

    loop {
        let n = read_some(&mut reader, &mut buf).map_err(|e| format!("read pcm: {e}"))?;
        if n == 0 {
            break;
        }
        let samples = bytes_to_f32(&buf[..n]);
        if samples.is_empty() {
            continue;
        }
        tr.push(&samples);
        drain(&mut tr);
        let position = tr.position();
        if position - last_position >= 0.25 {
            emit(json!({
                "type": "progress",
                "position": round3(position),
                "duration": round3(duration),
                "fraction": if duration > 0.0 { (position / duration).clamp(0.0, 1.0) } else { 0.0 },
            }));
            last_position = position;
        }
    }

    tr.finish();
    drain(&mut tr);
    let elapsed = started.elapsed().as_secs_f32();
    emit(json!({
        "type": "progress",
        "position": round3(tr.position()),
        "duration": round3(duration),
        "fraction": 1.0,
    }));
    emit(json!({
        "type": "done",
        "language": tr.lang(),
        "duration": round3(duration),
        "elapsed": round3(elapsed),
        "speed": if elapsed > 0.0 { (duration / elapsed * 100.0).round() / 100.0 } else { 0.0 },
    }));
    Ok(())
}

fn main() {
    let args = match parse_args() {
        Ok(a) => a,
        Err(e) => fail(&e),
    };
    let result = match args.mode.as_str() {
        "transcribe" => run_transcribe(&args),
        "detect" => run_detect(&args),
        other => Err(format!("unknown mode: {other}")),
    };
    if let Err(e) = result {
        fail(&e);
    }
}
