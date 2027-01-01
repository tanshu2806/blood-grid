use std::env;
use std::fs;
use std::process;

const MASK_53: u64 = 1u64 << 53;
const GOLDEN_GAMMA: u64 = 0x9E3779B97F4A7C15;
const MIX_1: u64 = 0xBF58476D1CE4E5B9;
const MIX_2: u64 = 0x94D049BB133111EB;

const GENERATOR_VERSION: &str = "splitmix64-v1";

struct SplitMix64 {
    state: u64,
}

impl SplitMix64 {
    fn new(seed: u64) -> Self {
        Self { state: seed }
    }

    fn next_u64(&mut self) -> u64 {
        self.state = self.state.wrapping_add(GOLDEN_GAMMA);

        let mut z = self.state;
        z = (z ^ (z >> 30)).wrapping_mul(MIX_1);
        z = (z ^ (z >> 27)).wrapping_mul(MIX_2);
        z ^= z >> 31;

        z
    }
}

struct Maze {
    width: usize,
    height: usize,
    seed: u64,
    grid: Vec<String>,
}

fn calculate_threshold(density_bps: u64) -> u64 {
    let quotient = MASK_53 / 10_000;
    let remainder = MASK_53 % 10_000;

    quotient * density_bps
        + (remainder * density_bps) / 10_000
}

fn generate_maze(
    width: usize,
    height: usize,
    seed: u64,
    density_bps: u64,
) -> Result<Maze, String> {
    if width == 0 || height == 0 {
        return Err("Dimensions must be positive.".to_string());
    }

    if density_bps > 10_000 {
        return Err("Density must be between 0 and 10000.".to_string());
    }

    let total_cells = width
        .checked_mul(height)
        .ok_or("Grid dimensions are too large.")?;

    let mut rng = SplitMix64::new(seed);
    let threshold = calculate_threshold(density_bps);

    let mut grid = Vec::with_capacity(height);

    for _y in 0..height {
        let mut row = String::with_capacity(width);

        for _x in 0..width {
            let random_value = rng.next_u64() >> 11;

            if random_value < threshold {
                row.push('#');
            } else {
                row.push('.');
            }
        }

        grid.push(row);
    }

    // Force start and goal to be walkable after generating every cell.
    let mut start_row: Vec<char> = grid[0].chars().collect();
    start_row[0] = '.';
    grid[0] = start_row.into_iter().collect();

    let mut goal_row: Vec<char> = grid[height - 1].chars().collect();
    goal_row[width - 1] = '.';
    grid[height - 1] = goal_row.into_iter().collect();

    debug_assert_eq!(grid.iter().map(|row| row.len()).sum::<usize>(), total_cells);

    Ok(Maze {
        width,
        height,
        seed,
        grid,
    })
}

fn write_json(maze: &Maze, output_path: &str) -> Result<(), String> {
    let mut json = String::new();

    json.push_str("{\n");
    json.push_str(&format!(
        "  \"generator\": \"{}\",\n",
        GENERATOR_VERSION
    ));
    json.push_str(&format!("  \"width\": {},\n", maze.width));
    json.push_str(&format!("  \"height\": {},\n", maze.height));
    json.push_str(&format!("  \"seed\": {},\n", maze.seed));
    json.push_str("  \"grid\": [\n");

    for (index, row) in maze.grid.iter().enumerate() {
        json.push_str(&format!("    \"{}\"", row));

        if index + 1 != maze.grid.len() {
            json.push(',');
        }

        json.push('\n');
    }

    json.push_str("  ],\n");
    json.push_str("  \"start\": [0, 0],\n");
    json.push_str(&format!(
        "  \"goal\": [{}, {}]\n",
        maze.width - 1,
        maze.height - 1
    ));
    json.push_str("}\n");

    fs::write(output_path, json)
        .map_err(|error| format!("Could not write output: {}", error))
}

fn parse_arguments() -> Result<(usize, usize, u64, u64, String), String> {
    let args: Vec<String> = env::args().skip(1).collect();

    let mut width: usize = 50;
    let mut height: usize = 50;
    let mut seed: u64 = 42;
    let mut density_bps: u64 = 2800;
    let mut output_path: Option<String> = None;

    let mut index = 0;

    while index < args.len() {
        if index + 1 >= args.len() {
            return Err(format!("Missing value for {}", args[index]));
        }

        let flag = &args[index];
        let value = &args[index + 1];

        match flag.as_str() {
            "--width" => {
                width = value.parse()
                    .map_err(|_| "Invalid width.".to_string())?;
            }
            "--height" => {
                height = value.parse()
                    .map_err(|_| "Invalid height.".to_string())?;
            }
            "--seed" => {
                seed = value.parse()
                    .map_err(|_| "Invalid unsigned 64-bit seed.".to_string())?;
            }
            "--density-bps" => {
                density_bps = value.parse()
                    .map_err(|_| "Invalid density.".to_string())?;
            }
            "--output" => {
                output_path = Some(value.clone());
            }
            _ => {
                return Err(format!("Unknown argument: {}", flag));
            }
        }

        index += 2;
    }

    let output_path = output_path
        .ok_or("--output is required.")?;

    Ok((width, height, seed, density_bps, output_path))
}

fn run() -> Result<(), String> {
    let (width, height, seed, density_bps, output_path) =
        parse_arguments()?;

    let maze = generate_maze(width, height, seed, density_bps)?;

    write_json(&maze, &output_path)?;

    println!("Generated {}x{} maze", width, height);
    println!("Seed: {}", seed);
    println!("Obstacle density: {} basis points", density_bps);
    println!("Output: {}", output_path);

    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("Error: {}", error);
        process::exit(1);
    }
}
