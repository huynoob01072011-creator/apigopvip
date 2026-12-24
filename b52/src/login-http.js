import { Session } from './session.js';

export async function httpLogin({ username, password, file }) {
  const session = new Session(null, { file, username, password });
  await session.refresh({ force: true });
  return session;
}
