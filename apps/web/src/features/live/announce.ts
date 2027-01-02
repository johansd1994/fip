import { useEffect, useRef, useState } from 'react';
import type { Schemas } from '../../lib/api';
import type { Connection } from './channel';
import { shownScore } from './labels';

/**
 * What is worth saying aloud: a score that changed and a connection that was lost.
 * Everything else is on screen for whoever goes to read it.
 */
export function useAnnouncement(items: Schemas['LiveMatch'][] | undefined, connection: Connection) {
  const [text, setText] = useState('');
  const scores = useRef(new Map<number, string>());
  const was = useRef(connection);

  useEffect(() => {
    const changes: string[] = [];
    for (const match of items ?? []) {
      const score = shownScore(match);
      if (!score) continue;
      const said = `${match.home.name} ${score.home}, ${match.away.name} ${score.away}`;
      const before = scores.current.get(match.id);
      if (before !== undefined && before !== said) {
        // A finished match shows its result at 90 minutes, which extra time can make lower.
        const confirmed = match.phase === 'finished' && match.result;
        changes.push(`${confirmed ? 'Resultado a los 90 minutos' : 'Marcador'}: ${said}.`);
      }
      scores.current.set(match.id, said);
    }
    if (changes.length) setText(changes.join(' '));
  }, [items]);

  useEffect(() => {
    if (was.current === 'connected' && connection !== 'connected') {
      setText('Se perdió la conexión en vivo.');
    }
    // Emptied, so that losing it again is said again.
    if (was.current !== 'connected' && connection === 'connected') setText('');
    was.current = connection;
  }, [connection]);

  return text;
}
