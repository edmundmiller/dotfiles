local Board = rex.block_type { name = 'dev.dotfiles.review.map', title = 'Dotfiles · Review' }
local function ink(hex, strong) return rex.tui.style { fg = hex, bold = strong or false } end
local mint, rose = ink('#60e5b4',true), ink('#ff8295',true)
local ice, dim, gold = ink('#87caff',true), ink('#909bb4'), ink('#ffcf75',true)
local bold = rex.tui.style { bold = true }
local function area(path)
  if path:match('pi%-roam') or path:match('meshify') then return 'Pi Roam' end
  if path:match('^packages/hey/') then return 'hey' end
  if path:match('^overlays/pi/') or path:match('test_pi_update') then return 'Pi packaging' end
  if path:match('mactraitorpro') or path:match('^modules/desktop/') then return 'Mac desktop' end
  if path:match('^modules/agents/') then return 'Pi runtime' end
  if path:match('^flake%.') then return 'Flake' end
  if path:match('^config/rex/') then return 'Rex' end
  return 'Other'
end
local function groupFiles(s)
  local groups, index, plus, minus, count, hidden = {}, {}, 0, 0, 0, 0
  for added,deleted,path in (s.stats or ''):gmatch('(%d+)\t(%d+)\t([^\n]+)') do
    local a,d = tonumber(added), tonumber(deleted)
    if not s.locks and (path:match('package%-lock%.json$') or path:match('%.lock$')) then
      hidden = hidden + a + d
    else
      local name = area(path)
      if not index[name] then
        index[name] = { name=name, files={}, n=0, added=0 }
        table.insert(groups, index[name])
      end
      local g = index[name]
      if (s.open or {})[path] then g.pending=true end
      g.n = g.n + a + d
      g.added = g.added+a
      table.insert(g.files,{path=path,a=a,d=d,n=a+d})
      plus,minus,count = plus+a,minus+d,count+1
    end
  end
  local function bySize(a,b) if a.n == b.n then return (a.name or a.path) < (b.name or b.path) end return a.n > b.n end
  table.sort(groups, bySize)
  for _, g in ipairs(groups) do table.sort(g.files, bySize) end
  return groups,plus,minus,count,hidden
end
local function selected(s)
  local groups = groupFiles(s)
  for i,g in ipairs(groups) do if g.name == s.area then return i,g,groups end end
  return 1,groups[1],groups
end
local bridge = os.getenv('HOME') .. '/.config/dotfiles/config/rex/review-map/bridge.py'
local function callBridge(data)
  local result=rex.exec({'/usr/bin/python3',bridge,'--request'},{stdin=rex.json.encode(data)})
  if not result or not result.ok then return {error='Review bridge failed'} end
  return rex.json.decode(result.stdout) or {error='Invalid bridge response'}
end

local function move(self,delta)
  local s = self.state
  local i,g,groups = selected(s)
  if not g then return end
  if s.detail then s.row = ((s.row or 1)-1+delta)%#g.files+1
  else s.area = groups[(i-1+delta)%#groups+1].name; s.row = 1 end
end
function Board.keys:j() move(self,1) end
function Board.keys:k() move(self,-1) end
function Board.keys:l() self.state.locks = not self.state.locks; self.state.row=1 end
function Board.keys:d() self.state.detail = not self.state.detail end
function Board.keys:x()
  local s = self.state
  local _,g = selected(s)
  if not g then return end
  local path = g.files[s.row or 1].path
  s.checked = s.checked or {}
  s.checked[path] = not s.checked[path] or nil
  s.detail = true
  if s.checked[path] then move(self,1) end
end
Board.on['terminal.program_status_changed'] = function(self,ev)
  local s=self.state
  local record=ev.record
  if not record or record.app~='pi' then return end
  if ev.block_id==s.piBlock then s.pi=record.state end
end

Board.methods.pair = {
  description='Pair this map once with its originating Pi process',
  args={pi='string',pid='number',status='string',hunk='string',pins='string',stats='string'},
  run=function(self,args)
    local s=self.state
    if s.piBlock then error('Already paired') end
    s.piBlock,s.pid,s.pi,s.hunk,s.stats=args.pi,args.pid,args.status,args.hunk,args.stats
    s.checked={}
    for path in args.pins:gmatch('[^\n]+') do s.checked[path]=true end
    return {paired=true}
  end,
}

local function request(self,action,paths)
  local s=self.state
  if not s.piBlock then s.message='Launch from Pi with bridge.py'; return end
  local reply=callBridge({action=action,paths=paths,pi=s.piBlock,pid=s.pid,hunk=s.hunk,sent=s.sent})
  if reply.error then s.message=reply.error; return end
  s.hunk,s.sent,s.message=reply.hunk or s.hunk,reply.sent or s.sent,reply.message
  s.open=reply.open
  if reply.stats~=s.stats then
    s.stats=reply.stats
    s.row=1
    local present={}
    for path in s.stats:gmatch('%d+\t%d+\t([^\n]+)') do present[path]=true end
    for path in pairs(s.checked or {}) do if not present[path] then s.checked[path]=nil end end
  end
end
function Board.keys:h()
  local s=self.state
  local _,g=selected(s)
  if not g then return end
  local paths={}
  for j,file in ipairs(g.files) do
    if not s.detail or j==(s.row or 1) then table.insert(paths,file.path) end
  end
  request(self,'open',paths)
end
function Board.keys:p()
  local paths={}
  for path,pinned in pairs(self.state.checked or {}) do
    if pinned then table.insert(paths,path) end
  end
  if #paths==0 then self.state.message='Pin files with x first'; return end
  table.sort(paths)
  request(self,'open',paths)
end
function Board.keys:g() request(self,'refresh') end
function Board.keys:r() request(self,'dispatch') end

Board.methods.snapshot = {description='Read the selected review scope',args={},run=function(self)
  local _,g = selected(self.state)
  return {area=g and g.name or '', files=g and g.files or {}, checked=self.state.checked or {}, open=self.state.open or {}, hunk=self.state.hunk, message=self.state.message}
end}
function Board:draw(frame)
  local s = self.state
  local function line(y,...) frame:print(1,y,...) end
  local groups,a,d,n,hidden = groupFiles(s)
  local i,g = selected(s)
  local pi = s.pi or 'unpaired'
  local rule = dim(' '..string.rep('─',66))
  line(1,ice(' REVIEW MAP'),dim('     /   DOTFILES      '),bold('PI  '),(pi=='blocked' and gold or mint)(pi))
  line(2,rule)
  line(3,gold(' h'),dim(' Hunk   '),gold('p'),dim(' pins   '),gold('g'),dim(' refresh   '),gold('r'),dim(' send human notes to Pi'))
  if not g then line(5,dim(s.message or ' No text changes loaded')); return end
  line(4,bold(' '..n..' files    '),mint('+'..a),rose('   -'..d),dim('     HEAD snapshot   /   '),s.locks and gold('locks included') or gold(hidden..' lock lines hidden'))
  line(6,dim('   AREA             CHURN                             FILES   LINES'))
  for j,item in ipairs(groups) do
    local len=math.max(1,math.floor(32*item.n/groups[1].n+0.5))
    local green=math.floor(len*item.added/math.max(1,item.n)+0.5)
    line(6+j,j==i and gold(' ▸ ') or '   ',(j==i and bold or dim)(string.format('%-15s',item.name)),
      item.pending and rose('! ') or '  ',mint(string.rep('━',green)),rose(string.rep('━',len-green)),
      dim(string.rep('·',32-len)),string.format('%6d%8d',#item.files,item.n))
  end
  local y=8+#groups
  local checked=s.checked or {}
  local done=0
  for _,file in ipairs(g.files) do if checked[file.path] then done=done+1 end end
  line(y,ice(' '..g.name),dim('   /   '..#g.files..' files'),gold('   '..done..' pinned'))
  line(y+1,rule)
  local row = s.row or 1
  local start=math.max(1,row-14)
  for j=start,math.min(#g.files,start+17) do
    local f=g.files[j]
    local name=f.path
    if #name>48 then name='...'..name:sub(-45) end
    local active=s.detail and j==row
    local pending=(s.open or {})[f.path]
    line(y+2+j-start,active and gold(' ▸ ') or '   ',pending and rose('! ') or checked[f.path] and gold('* ') or '  ',(active and gold or bold)(string.format('%-48s',name)),mint(string.format('%7s','+'..f.a)),rose(string.format('%7s','-'..f.d)))
  end
  y=y+3+math.min(18,#g.files-start+1)
  if s.detail then
    local path=g.files[row].path
    for pos=1,#path,64 do line(y,ice(' '..path:sub(pos,pos+63))); y=y+1 end
  end
  local pins=0
  for _,v in pairs(checked) do if v then pins=pins+1 end end
  line(y,rule)
  line(y+1,gold(' j/k'),dim(s.detail and ' files    ' or ' areas    '),gold('d'),dim(s.detail and ' back       ' or ' drill in   '),gold('l'),dim(' locks   '),gold('x'),dim(' pin file   '),bold(pins..' pinned'))
  local unresolved=0
  for _ in pairs(s.open or {}) do unresolved=unresolved+1 end
  line(y+2,rose(' ! '..unresolved..' files with notes'),dim('   ·   g refreshes Git + Hunk'))
  line(y+3,ice(' '..(s.message or 'Ready')))
  line(y+4,dim(' Before r, leave the Pi editor empty.'))
end
