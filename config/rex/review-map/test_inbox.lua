-- Exercise the block's public keys, events, snapshot and rendering without a server.
local board = { keys={}, on={}, methods={} }
local requests = {}
local agents = {
  a={session='one',label='alpha',title='Builder',state='working',pid=10,available=true},
  b={session='two',label='beta',title='Reviewer',state='blocked',pid=20,available=true},
  c={session='one',label='alpha',title='Tests',state='error',pid=30,available=true},
}
local function identity(v) return v end
rex = {
  block_type=function() return board end,
  tui={style=function() return identity end},
  json={encode=identity,decode=identity},
  exec=function(_,opts)
    table.insert(requests,opts.stdin)
    return {ok=true,stdout={agents=agents,message='Refreshed'}}
  end,
}
dofile('config/rex/review-map/init.lua')
local instance={state={piBlock='a',checked={['file.ts']=true},hunk='original'}}
local function snapshot() return board.methods.snapshot.run(instance) end
local function press(key) board.keys[key](instance) end
press('g')
local first=snapshot()
assert(first.view=='inbox' and first.rows[1].id=='b' and first.rows[2].id=='c')
local lines={}
board.draw(instance,{print=function(_,_,y,...) lines[y]=table.concat({...}) end})
assert(lines[9]:find('NEEDS YOU') and lines[10]:find('Reviewer'))
board.on['terminal.program_status_changed'](instance,{block_id='b',record={app='pi',state='done'}})
assert(snapshot().rows[1].id=='c' and snapshot().cursor=='b')
press('enter')
assert(requests[2].target=='b' and requests[2].session=='two' and requests[2].action=='focus')
press('j')
press('h')
assert(requests[3].target=='a' and requests[3].action=='diff')
press('r')
assert(#requests==3, 'Inbox must not dispatch review comments')
press('2')
assert(snapshot().view=='review' and snapshot().checked['file.ts'] and snapshot().hunk=='original')
press('1')
-- Removal events carry record IDs, not app names. A child clearing must not
-- remove the Pi root; the root clearing must not require a terminal close.
board.on['terminal.program_status_removed'](instance,{block_id='b',ids={'hey'},reason='clear'})
assert(#snapshot().rows==3 and snapshot().cursor=='a')
agents={a=agents.a,c=agents.c}
board.on['terminal.program_status_removed'](instance,{block_id='b',ids={''},reason='clear'})
local remaining=snapshot()
assert(#remaining.rows==2 and remaining.rows[1].id=='c' and remaining.rows[2].id=='a')
assert(remaining.cursor=='a' and remaining.checked['file.ts'] and remaining.hunk=='original')
board.on.block_closed(instance,{block_id='a'})
assert(#snapshot().rows==1 and snapshot().cursor=='c')
print('Inbox ordering, live events, stable targeting and review isolation passed')
