// Validate the complete private bundle and its redacted player against the actual wiki tooling.
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const [tools, baseDir] = process.argv.slice(2);
const { projectRunTimeline } = await import(pathToFileURL(path.join(tools, 'proof-run.mjs')));
const { validateProofArtifacts, validate } = await import(pathToFileURL(path.join(tools, 'make-proof-timelines.mjs')));
const { run, manifest, policy } = JSON.parse(fs.readFileSync(0, 'utf8'));
const timeline = projectRunTimeline(run, manifest);
const verdict = validateProofArtifacts({ manifest, timeline, column: 'frameStep', platform: 'ps3', baseDir, policy });
if (!verdict.fullApproval || verdict.errors.length) throw Error(JSON.stringify(verdict));
const player = structuredClone(timeline);
for (const key of ['runId','singleRun','timeBase','clipWindow','runTimeline','receipt','master','logs']) delete player[key];
for (const event of player.events) {
  delete event.sourceEventId;
  delete event.checkId;
}
const errors = validate(player, 'frameStep', 'ps3');
if (errors.length) throw Error(JSON.stringify(errors));
process.stdout.write(JSON.stringify({ timeline, player }));
