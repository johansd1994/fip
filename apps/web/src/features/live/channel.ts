import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { boardKey, historyKey } from './queries';

export type Connection = 'connecting' | 'connected' | 'reconnecting' | 'polling';

type Message =
  | { type: 'changed'; sequence: number; fixture_id: number }
  | { type: 'reset'; last_sequence: number }
  | { type: 'heartbeat'; database_available: boolean };

const FIRST_WAIT = 1_000;
const LONGEST_WAIT = 30_000;
/** The server speaks every 15 seconds: three in a row missing is a dead channel. */
const SILENCE = 45_000;
/** One read of the API turns into several messages: they are answered together. */
const SETTLE = 200;

/** Half of the growing wait is random, so that several tabs do not come back at once. */
const backoff = (attempt: number) =>
  Math.min(LONGEST_WAIT, FIRST_WAIT * 2 ** (attempt - 1)) * (0.5 + Math.random() / 2);

function address(position: number): string {
  const url = new URL('/api/v1/ws/live', window.location.href);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  url.searchParams.set('last_sequence', String(position));
  return url.href;
}

/**
 * The change channel. It only says what to read again; the data comes by REST.
 * `lastSequence` is the one of the board: there is nothing to listen to before it.
 */
export function useLiveChannel(lastSequence: number | undefined) {
  const client = useQueryClient();
  const [connection, setConnection] = useState<Connection>('connecting');
  const [database, setDatabase] = useState(true);
  const position = useRef(0);
  useEffect(() => {
    if (lastSequence !== undefined) position.current = lastSequence;
  }, [lastSequence]);
  const ready = lastSequence !== undefined;

  useEffect(() => {
    if (!ready) return;
    let socket: WebSocket | undefined;
    let next: ReturnType<typeof setTimeout>;
    let settling: ReturnType<typeof setTimeout> | undefined;
    let silence: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;
    let lost = false;
    let gone = false;
    const changed = new Set<number>();
    const everything = () => void client.invalidateQueries({ queryKey: ['live'] });
    const reread = () => {
      settling = undefined;
      void client.invalidateQueries({ queryKey: boardKey });
      for (const id of changed) void client.invalidateQueries({ queryKey: historyKey(id) });
      changed.clear();
    };

    function connect() {
      const own = new WebSocket(address(position.current));
      socket = own;
      const heard = () => {
        clearTimeout(silence);
        silence = setTimeout(() => {
          own.close();
          down();
        }, SILENCE);
      };
      // Once per socket: the close of a silent one may come much later.
      const down = () => {
        if (gone || socket !== own) return;
        socket = undefined;
        clearTimeout(silence);
        lost = true;
        attempts += 1;
        setConnection(attempts > 2 ? 'polling' : 'reconnecting');
        next = setTimeout(connect, backoff(attempts));
      };
      own.onopen = () => {
        heard();
        setConnection('connected');
        setDatabase(true);
        // What the board missed while down includes what is never announced.
        if (lost) everything();
        lost = false;
      };
      own.onmessage = (event) => {
        if (socket !== own) return;
        heard();
        // Only a server that talks ends the waits: a full one accepts and closes.
        attempts = 0;
        const message = JSON.parse(event.data) as Message;
        if (message.type === 'changed') {
          position.current = message.sequence;
          changed.add(message.fixture_id);
          settling ??= setTimeout(reread, SETTLE);
        } else if (message.type === 'reset') {
          position.current = message.last_sequence;
          everything();
        } else if (message.type === 'heartbeat') {
          setDatabase(message.database_available);
        }
      };
      own.onclose = down;
    }

    // Deferred, so that a mount undone at once (StrictMode) never opens a socket.
    next = setTimeout(connect, 0);
    return () => {
      gone = true;
      clearTimeout(next);
      clearTimeout(settling);
      clearTimeout(silence);
      socket?.close();
    };
  }, [ready, client]);

  return { connection, database };
}
