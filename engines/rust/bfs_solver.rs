use std::env;
use std::fs;
use std::io::{self, Read, Write};
use std::process;
use std::time::Instant;

struct Maze {
    width: usize,
    height: usize,
    sx: usize,
    sy: usize,
    gx: usize,
    gy: usize,
    grid: Vec<u8>,
}

struct BfsWorkspace {
    visited: Vec<u32>,
    parent: Vec<i32>,
    queue: Vec<usize>,
    path_buf: Vec<usize>,
    stamp: u32,
}

impl BfsWorkspace {
    fn new(max_cells: usize) -> Self {
        Self {
            visited: vec![0; max_cells],
            parent: vec![-1; max_cells],
            queue: vec![0; max_cells],
            path_buf: Vec::with_capacity(max_cells),
            stamp: 0,
        }
    }

    fn ensure_capacity(&mut self, size: usize) {
        if self.visited.len() < size {
            self.visited.resize(size, 0);
            self.visited.fill(0);
            self.parent.resize(size, -1);
            self.queue.resize(size, 0);
            self.stamp = 0;
        }
    }

    fn solve(&mut self, m: &Maze) -> (bool, usize) {
        let width = m.width;
        let height = m.height;
        let size = width * height;
        self.ensure_capacity(size);

        let start_idx = m.sy * width + m.sx;
        let goal_idx = m.gy * width + m.gx;
        let grid = &m.grid;

        if grid[start_idx] == b'#' || grid[goal_idx] == b'#' {
            self.path_buf.clear();
            return (false, 0);
        }

        if start_idx == goal_idx {
            self.path_buf.clear();
            self.path_buf.push(start_idx);
            return (true, 0);
        }

        self.stamp += 1;
        if self.stamp == 0x7FFF_FFFF {
            self.visited.fill(0);
            self.stamp = 1;
        }
        let s = self.stamp;

        let mut head: usize = 0;
        let mut tail: usize = 0;
        self.visited[start_idx] = s;
        self.parent[start_idx] = -1;
        self.queue[tail] = start_idx;
        tail += 1;

        let mut found = false;
        // Canonical 4-direction order: Right (+1,0), Down (0,+1), Left (-1,0), Up (0,-1)
        while head < tail {
            let cur = self.queue[head];
            head += 1;
            if cur == goal_idx {
                found = true;
                break;
            }
            let cx = cur % width;
            let cy = cur / width;

            if cx + 1 < width {
                let n = cur + 1;
                if self.visited[n] != s && grid[n] == b'.' {
                    self.visited[n] = s;
                    self.parent[n] = cur as i32;
                    self.queue[tail] = n;
                    tail += 1;
                }
            }
            if cy + 1 < height {
                let n = cur + width;
                if self.visited[n] != s && grid[n] == b'.' {
                    self.visited[n] = s;
                    self.parent[n] = cur as i32;
                    self.queue[tail] = n;
                    tail += 1;
                }
            }
            if cx > 0 {
                let n = cur - 1;
                if self.visited[n] != s && grid[n] == b'.' {
                    self.visited[n] = s;
                    self.parent[n] = cur as i32;
                    self.queue[tail] = n;
                    tail += 1;
                }
            }
            if cy > 0 {
                let n = cur - width;
                if self.visited[n] != s && grid[n] == b'.' {
                    self.visited[n] = s;
                    self.parent[n] = cur as i32;
                    self.queue[tail] = n;
                    tail += 1;
                }
            }
        }

        self.path_buf.clear();
        if !found {
            return (false, 0);
        }

        let mut node = goal_idx as i32;
        while node != -1 {
            self.path_buf.push(node as usize);
            node = self.parent[node as usize];
        }
        self.path_buf.reverse();
        (true, self.path_buf.len() - 1)
    }
}

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonParser<'a> {
    fn new(src: &'a str) -> Self {
        Self { bytes: src.as_bytes(), pos: 0 }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() {
            match self.bytes[self.pos] {
                b' ' | b'\t' | b'\n' | b'\r' => self.pos += 1,
                _ => break,
            }
        }
    }

    fn expect(&mut self, c: u8) -> Result<(), String> {
        self.skip_ws();
        if self.pos >= self.bytes.len() || self.bytes[self.pos] != c {
            return Err(format!("Expected '{}' in JSON", c as char));
        }
        self.pos += 1;
        Ok(())
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.skip_ws();
        self.expect(b'"')?;
        let mut out = String::new();
        while self.pos < self.bytes.len() && self.bytes[self.pos] != b'"' {
            if self.bytes[self.pos] == b'\\' && self.pos + 1 < self.bytes.len() {
                self.pos += 1;
                let esc = self.bytes[self.pos];
                self.pos += 1;
                match esc {
                    b'"' | b'\\' | b'/' => out.push(esc as char),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    _ => out.push(esc as char),
                }
            } else {
                out.push(self.bytes[self.pos] as char);
                self.pos += 1;
            }
        }
        self.expect(b'"')?;
        Ok(out)
    }

    fn parse_int(&mut self) -> Result<i64, String> {
        self.skip_ws();
        let mut neg = false;
        if self.pos < self.bytes.len() && self.bytes[self.pos] == b'-' {
            neg = true;
            self.pos += 1;
        }
        let mut val: i64 = 0;
        let start = self.pos;
        while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_digit() {
            val = val * 10 + (self.bytes[self.pos] - b'0') as i64;
            self.pos += 1;
        }
        if self.pos == start {
            return Err("Expected integer in JSON".to_string());
        }
        Ok(if neg { -val } else { val })
    }

    fn skip_value(&mut self) -> Result<(), String> {
        self.skip_ws();
        if self.pos >= self.bytes.len() {
            return Err("Unexpected EOF".to_string());
        }
        match self.bytes[self.pos] {
            b'"' => { let _ = self.parse_string()?; }
            b'[' => {
                self.pos += 1;
                self.skip_ws();
                if self.pos < self.bytes.len() && self.bytes[self.pos] == b']' {
                    self.pos += 1;
                    return Ok(());
                }
                loop {
                    self.skip_value()?;
                    self.skip_ws();
                    if self.pos < self.bytes.len() && self.bytes[self.pos] == b',' {
                        self.pos += 1;
                        continue;
                    }
                    self.expect(b']')?;
                    break;
                }
            }
            b'{' => {
                self.pos += 1;
                self.skip_ws();
                if self.pos < self.bytes.len() && self.bytes[self.pos] == b'}' {
                    self.pos += 1;
                    return Ok(());
                }
                loop {
                    let _ = self.parse_string()?;
                    self.expect(b':')?;
                    self.skip_value()?;
                    self.skip_ws();
                    if self.pos < self.bytes.len() && self.bytes[self.pos] == b',' {
                        self.pos += 1;
                        continue;
                    }
                    self.expect(b'}')?;
                    break;
                }
            }
            _ => {
                while self.pos < self.bytes.len() {
                    match self.bytes[self.pos] {
                        b',' | b'}' | b']' | b' ' | b'\n' | b'\r' | b'\t' => break,
                        _ => self.pos += 1,
                    }
                }
            }
        }
        Ok(())
    }

    fn parse_maze(&mut self) -> Result<Maze, String> {
        let mut width: i64 = 0;
        let mut height: i64 = 0;
        let mut sx: i64 = 0;
        let mut sy: i64 = 0;
        let mut gx: i64 = 0;
        let mut gy: i64 = 0;
        let mut has_start = false;
        let mut has_goal = false;
        let mut has_grid = false;
        let mut rows: Vec<String> = Vec::new();

        self.expect(b'{')?;
        self.skip_ws();
        if self.pos < self.bytes.len() && self.bytes[self.pos] == b'}' {
            return Err("Empty JSON object".to_string());
        }
        loop {
            let key = self.parse_string()?;
            self.expect(b':')?;
            match key.as_str() {
                "width" => width = self.parse_int()?,
                "height" => height = self.parse_int()?,
                "start" => {
                    self.expect(b'[')?;
                    sx = self.parse_int()?;
                    self.expect(b',')?;
                    sy = self.parse_int()?;
                    self.expect(b']')?;
                    has_start = true;
                }
                "goal" => {
                    self.expect(b'[')?;
                    gx = self.parse_int()?;
                    self.expect(b',')?;
                    gy = self.parse_int()?;
                    self.expect(b']')?;
                    has_goal = true;
                }
                "grid" => {
                    self.expect(b'[')?;
                    self.skip_ws();
                    if self.pos < self.bytes.len() && self.bytes[self.pos] == b']' {
                        self.pos += 1;
                    } else {
                        loop {
                            rows.push(self.parse_string()?);
                            self.skip_ws();
                            if self.pos < self.bytes.len() && self.bytes[self.pos] == b',' {
                                self.pos += 1;
                                continue;
                            }
                            self.expect(b']')?;
                            break;
                        }
                    }
                    has_grid = true;
                }
                _ => self.skip_value()?,
            }
            self.skip_ws();
            if self.pos < self.bytes.len() && self.bytes[self.pos] == b',' {
                self.pos += 1;
                continue;
            }
            self.expect(b'}')?;
            break;
        }
        if width <= 0 || height <= 0 {
            return Err("Invalid dimensions".to_string());
        }
        if !has_grid || !has_start || !has_goal {
            return Err("Missing required maze field".to_string());
        }
        if sx < 0 || sy < 0 || sx >= width || sy >= height {
            return Err("Start out of bounds".to_string());
        }
        if gx < 0 || gy < 0 || gx >= width || gy >= height {
            return Err("Goal out of bounds".to_string());
        }
        let w = width as usize;
        let h = height as usize;
        if rows.len() != h {
            return Err("Row count mismatch".to_string());
        }
        let mut grid = Vec::with_capacity(w * h);
        for row in rows {
            if row.len() != w {
                return Err("Row width mismatch".to_string());
            }
            for &b in row.as_bytes() {
                if b != b'.' && b != b'#' {
                    return Err("Invalid grid symbol".to_string());
                }
                grid.push(b);
            }
        }
        Ok(Maze {
            width: w,
            height: h,
            sx: sx as usize,
            sy: sy as usize,
            gx: gx as usize,
            gy: gy as usize,
            grid,
        })
    }
}

fn load_rush_batch(path: &str) -> Result<Vec<Maze>, String> {
    let text = fs::read_to_string(path).map_err(|e| format!("Could not read batch: {}", e))?;
    let mut lines = text.lines();
    let count: usize = lines.next().ok_or("Empty batch")?.trim().parse().map_err(|_| "Bad count")?;
    let mut mazes = Vec::with_capacity(count);
    for _ in 0..count {
        let header = lines.next().ok_or("Truncated header")?;
        let parts: Vec<&str> = header.split_whitespace().collect();
        if parts.len() < 7 {
            return Err("Malformed maze header".to_string());
        }
        let width: usize = parts[0].parse().map_err(|_| "Bad width")?;
        let height: usize = parts[1].parse().map_err(|_| "Bad height")?;
        let sx: usize = parts[2].parse().map_err(|_| "Bad sx")?;
        let sy: usize = parts[3].parse().map_err(|_| "Bad sy")?;
        let gx: usize = parts[4].parse().map_err(|_| "Bad gx")?;
        let gy: usize = parts[5].parse().map_err(|_| "Bad gy")?;
        let grid_str = lines.next().ok_or("Truncated grid")?;
        if grid_str.len() != width * height {
            return Err("Grid size mismatch".to_string());
        }
        mazes.push(Maze {
            width,
            height,
            sx,
            sy,
            gx,
            gy,
            grid: grid_str.as_bytes().to_vec(),
        });
    }
    Ok(mazes)
}

fn run() -> Result<(), String> {
    let args: Vec<String> = env::args().skip(1).collect();
    let mut batch_path: Option<String> = None;
    let mut mode = "race".to_string();
    let mut warmup: usize = 3;
    let mut reps: usize = 15;
    let mut budget_ms: u64 = 200;

    let mut i = 0;
    while i < args.len() {
        if i + 1 >= args.len() {
            return Err(format!("Missing value for {}", args[i]));
        }
        match args[i].as_str() {
            "--batch" => batch_path = Some(args[i + 1].clone()),
            "--mode" => mode = args[i + 1].clone(),
            "--warmup" => warmup = args[i + 1].parse().map_err(|_| "Bad warmup")?,
            "--reps" => reps = args[i + 1].parse().map_err(|_| "Bad reps")?,
            "--budget-ms" => budget_ms = args[i + 1].parse().map_err(|_| "Bad budget-ms")?,
            other => return Err(format!("Unknown argument: {}", other)),
        }
        i += 2;
    }

    if let Some(path) = batch_path {
        let mazes = load_rush_batch(&path)?;
        let max_cells = mazes.iter().map(|m| m.width * m.height).max().unwrap_or(0);
        let mut ws = BfsWorkspace::new(max_cells);

        if mode == "race" {
            for _ in 0..warmup {
                for m in &mazes {
                    let _ = std::hint::black_box(ws.solve(m));
                }
            }
            let mut rep_ns: Vec<u128> = Vec::with_capacity(reps);
            let mut found_count: u64 = 0;
            let mut checksum: u64 = 0;
            for _ in 0..reps {
                let mut fc: u64 = 0;
                let mut cs: u64 = 0;
                let t0 = Instant::now();
                for m in &mazes {
                    let (found, len) = ws.solve(m);
                    if found {
                        fc += 1;
                        cs += len as u64;
                    }
                }
                rep_ns.push(t0.elapsed().as_nanos());
                found_count = fc;
                checksum = cs;
            }
            let total_ns: u128 = rep_ns.iter().sum();
            let mut sorted = rep_ns.clone();
            sorted.sort();
            let mid = sorted.len() / 2;
            let median_ns = if sorted.len() % 2 == 1 {
                sorted[mid]
            } else {
                (sorted[mid - 1] + sorted[mid]) / 2
            };
            let mean_ns = total_ns as f64 / reps as f64;
            let completed = (mazes.len() * reps) as u64;
            let throughput = if total_ns > 0 {
                completed as f64 / (total_ns as f64 / 1e9)
            } else {
                0.0
            };
            let ns_str: Vec<String> = rep_ns.iter().map(|v| v.to_string()).collect();
            println!(
                "{{\"engine\":\"rust\",\"mode\":\"race\",\"mazes_per_rep\":{},\"warmup\":{},\"reps\":{},\"rep_ns\":[{}],\"total_ns\":{},\"mean_ns\":{},\"median_ns\":{},\"completed_mazes\":{},\"throughput_mazes_per_sec\":{:.2},\"found_count_per_rep\":{},\"path_length_sum_per_rep\":{}}}",
                mazes.len(), warmup, reps, ns_str.join(","), total_ns, mean_ns.round() as u128, median_ns, completed, throughput, found_count, checksum
            );
            return Ok(());
        }

        if mode == "blink" {
            for _ in 0..warmup {
                for m in &mazes {
                    let _ = std::hint::black_box(ws.solve(m));
                }
            }
            let budget_ns = (budget_ms as u128) * 1_000_000;
            let mut completed: u64 = 0;
            let mut found_total: u64 = 0;
            let mut checksum: u64 = 0;
            let mut idx: usize = 0;
            let t0 = Instant::now();
            let elapsed_ns: u128 = loop {
                let (found, len) = ws.solve(&mazes[idx]);
                if found {
                    found_total += 1;
                    checksum += len as u64;
                }
                completed += 1;
                idx += 1;
                if idx == mazes.len() {
                    idx = 0;
                }
                let e = t0.elapsed().as_nanos();
                if e >= budget_ns {
                    break e;
                }
            };
            let throughput = if elapsed_ns > 0 {
                completed as f64 / (elapsed_ns as f64 / 1e9)
            } else {
                0.0
            };
            println!(
                "{{\"engine\":\"rust\",\"mode\":\"blink\",\"budget_ms\":{},\"completed_mazes\":{},\"elapsed_ns\":{},\"throughput_mazes_per_sec\":{:.2},\"found_total\":{},\"path_length_sum\":{}}}",
                budget_ms, completed, elapsed_ns, throughput, found_total, checksum
            );
            return Ok(());
        }

        return Err(format!("Unknown mode: {}", mode));
    }

    let mut raw = String::new();
    io::stdin().read_to_string(&mut raw).map_err(|e| format!("stdin read failed: {}", e))?;
    let mut parser = JsonParser::new(&raw);
    let m = parser.parse_maze()?;
    let mut ws = BfsWorkspace::new(m.width * m.height);
    let (found, path_length) = ws.solve(&m);

    let mut out = String::from("{\"found\":");
    out.push_str(if found { "true" } else { "false" });
    out.push_str(",\"path\":[");
    if found {
        for (i, idx) in ws.path_buf.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str(&format!("[{},{}]", idx % m.width, idx / m.width));
        }
    }
    out.push_str(&format!("],\"path_length\":{}}}\n", path_length));
    io::stdout().write_all(out.as_bytes()).map_err(|e| format!("stdout write failed: {}", e))?;
    Ok(())
}

fn main() {
    if let Err(err) = run() {
        eprintln!("Error: {}", err);
        process::exit(1);
    }
}
