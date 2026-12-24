import { loadEnvFile } from 'node:process';
import { fileURLToPath } from 'node:url';

const projectDirectory = fileURLToPath(new URL('../', import.meta.url));

export async function runSingleGame(game) {
  try {
    loadEnvFile(new URL('../.env', import.meta.url));
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  process.chdir(projectDirectory);
  const { run } = await import('./cli.js');
  await run({ fixedGame: game, printEvents: true, defaultNoServer: true });
}
