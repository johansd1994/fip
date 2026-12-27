// HTTP wrapper of the synthetic API. What it answers is typed in replies.ts.
import { createServer } from 'node:http';
import { API_PORT, HOST } from '../ports.ts';
import { answer } from './replies.ts';

createServer((request, response) => {
  let body = '';
  request.on('data', (chunk) => (body += chunk));
  request.on('end', () => {
    const url = new URL(request.url, `http://${HOST}`);
    const reply = answer(url, request.method, body);
    response.writeHead(reply.status ?? 200, { 'Content-Type': 'application/json' });
    response.end(JSON.stringify(reply.body));
  });
}).listen(API_PORT, HOST);
