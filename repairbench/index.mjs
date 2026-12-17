import { definePluginEntry } from 'openclaw/plugin-sdk/plugin-entry';
import { runToolRequest, resumeToolRequest } from '@clawdbot/lobster/core';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync, mkdirSync, writeFileSync, lstatSync } from 'node:fs';
import { resolve } from 'node:path';
import { createInterface } from 'node:readline/promises';

const dir = import.meta.dirname;
const manifest = JSON.parse(readFileSync(resolve(dir, 'openclaw.plugin.json')));
const check = (test, message) => { if (!test) throw Error(message); };
const hash = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const signature = r => hash([r.id, r.run, r.created, r.version, r.data]);
const reference = r => r.stamp.slice(0, 12); // public revision label, not a credential
const files = ['bench.py','shift.lobster','index.mjs'];
const version = hash(files.map(f=>readFileSync(resolve(dir,f),'utf8')));

function context(state) {
  // OpenClaw captures plugins in a temporary directory per process.
  // Give Lobster a stable, byte-checked workflow for cross-process resume.
  const root = state.resolveStateDir(process.env);
  const cwd = resolve(root, 'clinic-versions', version);
  mkdirSync(cwd,{recursive:true,mode:0o700});
  check(lstatSync(cwd).isDirectory(), 'Invalid version folder.');
  for (const file of files.slice(0,2)) {
    const source = readFileSync(resolve(dir,file));
    const dest = resolve(cwd,file);
    try {writeFileSync(dest,source,{flag:'wx',mode:0o400});}
    catch(err) {if (err.code !== 'EEXIST') throw err;}
    check(lstatSync(dest).isFile() && source.equals(readFileSync(dest)), 'Snapshot mismatch.');
  }
  return {cwd, env:{LOBSTER_STATE_DIR:resolve(root, 'clinic-lobster')}, signal:AbortSignal.timeout(15000)};
}

const reserve = 'D1100';
const order = ['T1','T2','T3','T4','T5','T6'];
function standbyIndex(data) {
  return order.findIndex((key,i)=>{
    const item = data.tickets[key];
    return data.slots[i] === 'WAIT' && item.skill === 'patch' && item.starts.includes('1100');
  });
}

function show(record) {
  const {id,stage,data} = record;
  const slots = record.finalSlots ?? data.slots;
  const booked = slots.filter(s=>s!=='WAIT');
  const rush = order.filter((key,i)=>data.tickets[key].urgent && slots[i]!=='WAIT');
  const lines = [
    'Repair Bench   /   Fictional costume clinic',
    'Case ' + id + '   |   ' + reference(record) + '   |   ' + stage,
    'Closed ' + (data.closed.join(', ') || 'none') + '   |   D1100 ' + (booked.includes(reserve)?'approved':'closed'),
    'Checked ' + booked.length + '/6 repairs   |   ' + rush.length + '/3 rush jobs'
  ];
  for (const [i,key] of order.entries()) {
    const item=data.tickets[key];
    if (item.booked !== slots[i]) lines.push(key+'  '+item.repair.padEnd(8)+' '+item.booked+'  ->  '+slots[i]);
  }
  lines.push('Card   '+slots.join(','));
  if (stage==='needs_approval') lines.push('Standby can save one repair. Awaiting a decision.');
  console.log(lines.join('\n'));
}

async function execute(state, op, id, input, pause) {
  check(/^[a-z][a-z0-9-]{0,23}$/.test(id),'Use a short lowercase case name.');
  const db = state.openKeyedStoreV2({namespace:'clinic-v2',retention:'retained'});
  let seen = await db.observe(id);
  const save = async value => {
    const result = await db.compareAndApply(id,seen.comparison,{operation:'update',action:'set',value});
    check(result.status==='applied','Another operation changed this case. Check its current status.');
  };
  const record = seen.value;
  if (op==='status') {
    check(record, 'Unknown case.');
    return show(record);
  }
  if (op==='compare' || op==='revise') {
    check(op==='compare' ? !record : !!record, op==='compare'?'Case exists. Use revise.':'Unknown case.');
    check(record?.stage !== 'resuming','Release in progress.');
    const closed = input.join(' ')==='clear' ? [] : [...new Set(input)].sort();
    check(closed.every(v => /^[ABC]10(00|30)$/.test(v)), 'Unknown shift.');
    const ctx = context(state);
    const args = {closed,python:process.env.REPAIR_PYTHON || 'python3'};
    const result = await runToolRequest({filePath:resolve(ctx.cwd,'shift.lobster'),args,ctx});
    check(result.ok && result.status === 'needs_approval','Regular-hours workflow failed.');
    const gate = result.requiresApproval;
    const data = gate.items[0];
    check(data?.slots.length===6 && !data.slots.includes(reserve) && hash(data.closed)===hash(closed),
          'Closure or regular plan mismatch.');
    const next = {id,run:randomUUID(),stage:result.status,created:Date.now(),version,data};
    next.stamp = signature(next);
    if (standbyIndex(data)<0) {
      const cancel = await resumeToolRequest({token:gate.resumeToken,approved:false,ctx});
      check(cancel.status==='cancelled','Could not close checkpoint.');
      next.stage = 'no benefit';
    } else next.token = gate.resumeToken;
    await save(next);
    if (record?.token) {
      // The authoritative row has already invalidated the old approval.
      await resumeToolRequest({token:record.token,approved:false,ctx});
    }
    return show(next);
  }
  check(record && input === reference(record) && record.stamp === signature(record)
        && record.id === id && record.version === version, 'Stale or unknown revision. No change.');
  const age = Date.now() - record.created;
  check(age>=0 && age<1800000,'Expired revision. Replan.');
  if (op!=='resume') check(record.stage==='needs_approval', 'No pending decision. No change.');
  if (op==='approve') {
    await save({...record,stage:'approved',approval:record.stamp});
    console.log('OpenClaw saved approval for '+id+' / '+input+'.');
    if (pause) {
      const prompt=createInterface({input:process.stdin,output:process.stdout});
      try {await prompt.question('Press Enter to resume. ');} finally {prompt.close();}
    }
    return execute(state,'resume',id,input,false);
  }
  const permit = op==='resume';
  if (permit) check(record.stage==='approved' && record.approval===record.stamp, 'Approval required or already consumed.');
  const ctx = context(state);
  await save({...record,stage:'resuming'});
  seen = await db.observe(id);
  check(seen.value.stage==='resuming' && seen.value.stamp===record.stamp,'Lost claim.');
  const result=await resumeToolRequest({token:record.token,approved:permit,ctx});
  check(result.ok && result.status===(permit?'ok':'cancelled'), 'Could not resume safely.');
  const final = {...record,stage:permit?'released':'cancelled'};
  delete final.token;
  if (permit) {
    const checked = result.output[0];
    check(hash(checked)===hash(record.data),'Rechecked roster changed.');
    const i=standbyIndex(checked);
    check(i>=0,'No eligible ticket.');
    const slots=[...checked.slots];
    slots[i]=reserve;
    const used=slots.filter(s=>s!=='WAIT');
    check(new Set(used).size===used.length && !used.some(s=>checked.closed.includes(s)), 'Shift conflict.');
    final.finalSlots=slots;
  }
  await save(final);
  show(final);
}

export default definePluginEntry({
  id:'repairbench',name:'Repair Bench',
  register(api) {
    api.registerCli(({program})=>{
      const group=program.command('repairbench').description(manifest.description);
      const call=async (...args)=>{
        try {await execute(api.runtime.state,...args);}
        catch (err) {console.error('Stopped: '+err.message);process.exitCode=1;}
      };
      for (const op of ['compare','revise']) group.command(op+' <case> <slots...>').action((id,slots)=>call(op,id,slots));
      for (const op of ['resume','decline']) group.command(op+' <case> <revision>').action((id,rev)=>call(op,id,rev));
      group.command('approve <case> <revision>').option('--pause','Wait after approval').action((id,rev,opts)=>call('approve',id,rev,opts.pause));
      group.command('status <case>').action(id=>call('status',id));
    },{descriptors:manifest.cliCommands});
  }
});
