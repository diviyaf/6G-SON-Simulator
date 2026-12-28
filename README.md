6G SON simulator: user guide
Dec 28, 2026 · diviya
This guide shows how to start the simulator and use it. The simulator imitates a 6G radio network, breaks it in ways you choose, and lets AI agents repair it while you watch and approve. Everything runs on your own computer, and no real equipment is involved.
For what SON means and how the simulator works inside, see the companion document, 6G SON backend: design and diagrams.
Install and start
You need Python 3.11 or later and the file son6g-fullstack.zip. To check your version, run python3 --version (on Windows, python --version).
1.
Unzip the file.
2.
Open a terminal in the unzipped son6g folder.
3.
Run the commands for your system. The install step needs internet access and can take a few minutes.
macOS and Linux
cd backend python3 -m venv .venv . .venv/bin/activate pip install -e ".[dev]" uvicorn son.api:app --port 8000
Windows (PowerShell)
cd backend python -m venv .venv .venv\Scripts\Activate.ps1 pip install -e ".[dev]" uvicorn son.api:app --port 8000
The simulator is ready when the terminal shows Uvicorn running on http://127.0.0.1:8000. Open http://localhost:8000 in your browser and keep the terminal open.
To stop, press Ctrl+C in the terminal. The network and its change history are not saved.
To start again later, open a terminal in backend, run the activate line, then the uvicorn line. You do not install again.
1 / 10
These steps were tested on Linux with Python 3.13. The Windows and macOS commands are the standard equivalents and have not been tested.
Your first five minutes
1.
Watch a repair. The simulator opens with Bad config push: six cells have wrong handover settings, and one antenna points into the ground. Within a few seconds the Activity list shows the Mobility agent correcting them.
2.
Compare. Scroll to the chart. The bright line is the network with agents. The dim line is the same network left alone. The gap is what the agents achieved.
3.
Be the approver. Open the Situation menu and choose Night. After about 20 to 30 seconds a pink card appears: an agent wants to switch off large cells to save power. Read the forecast, then choose Approve or Decline.
4.
Try it yourself. Click a cell on the map, move a slider and select Try in the twin. You see the forecast before anything changes.
5.
Look back. Open Changes on the left and expand a row to see why it was made and what it achieved.
Network time runs about 13 times faster than real time. An approval card expires after about 45 real seconds, so select Pause if you want longer to think.
2 / 10
Using each screen
Operate
This is the main screen: the live map, the goals, what agents are doing and the comparison chart.
Control
What it does
Situation
Starts a new scenario and resets the network
3 / 10
Control What it does
Ask me always
Every change waits for you
Ask me when risky
Only high-risk changes wait for you. This is the default
Run alone
Nothing waits except changes to goals
Built-in agents
Turns the five scripted agents on or off
Pause
Freezes network time
Search (Ctrl+K, or Cmd+K on a Mac)
Jumps to any cell, screen, situation or control
On the map:
•
Lighter ground means better signal.
•
Each petal is a large cell, and each circle is a small one. They fill up with load and turn pink when full.
•
A dashed outline means the cell is asleep. Pink with the word off means it has failed.
•
White dots are people being served. Pink dots are people who are not.
Under Goals, pink means a goal is missed. Select the min or max button beside a goal to change its target or importance.
Cell panel
Click a cell to open it. The sliders set tilt, power, offset and handover margin. Try in the twin only forecasts. Propose sends the change through the same checks as an agent’s change, so it can be refused or held for approval.
4 / 10
Agents
Here you can put Claude in charge or copy the settings for connecting your own agent. The page also lists the checks every change goes through.
Changes
This is the full history. Expand a row to see the reason, the forecast and the measured result. Select Undo to reverse a change that is still in place.
5 / 10
Status
Meaning
Measuring
Applied less than 50 seconds of network time ago
Kept
Measured and left in place
Undone
Reversed by you, an agent or the guardrail
Stopped by twin
Refused, because the forecast was worse
Waiting for you
Needs Approve or Decline
Declined
You said no
Expired
Nobody answered in time, or the network had moved on
Applied
A change of goal that you approved
Tools
Call any agent tool by hand and see exactly what an agent sees. It is a good way to learn the tools before connecting an agent. Start with get_network_brief and its empty arguments.
6 / 10
Results
Saved benchmark results: each situation with agents and without, averaged over 20 random networks.
Situations to try
Situation
What happens
What to look for
Steady day
Normal busy traffic
Small balancing moves. A quiet starting point for your own experiments
Radio failure
A central cell, M1A, goes off air
Healer re-aims a neighbour, then Balancer spreads the load
Arena event
70 extra people arrive around the arena
Agents help but cannot meet every goal: there is too little capacity
Night
Demand falls to a tenth and the power target drops
Saver puts small cells to sleep by itself, then asks you about large ones
7 / 10
Situation What happens What to look for
New cell
A cell starts with a clashing identity and no neighbours
Integrator fixes both, and the cell starts taking traffic
Bad config push
Wrong handover settings on six cells, one bad tilt
Handover failures fall. This is the clearest gain
The two lines on the chart can touch or cross for a while, most often on a Steady day or with a New cell, because little is wrong. For a fair comparison, use the averages on the Results screen.
A useful experiment: turn the built-in agents off, start Radio failure and try to repair it yourself. The Tools screen can help: call plan_with_son with {"function": "self_healing"}.
Connecting an AI agent
The simulator must be running. Turn the built-in agents off first if you want your agent to work alone.
Claude, from the Agents screen
Stop the simulator, set your Anthropic API key, and start it again. Usage is billed to that key.
export ANTHROPIC_API_KEY="your-key" # macOS and Linux uvicorn son.api:app --port 8000
$env:ANTHROPIC_API_KEY="your-key" # Windows PowerShell uvicorn son.api:app --port 8000
Open Agents, edit the instruction if you like, and select Hand over. The built-in agents stand back until Claude finishes. This feature has been tested only with a stand-in for the Anthropic service, so treat your first run as a trial.
Claude Code or another MCP client
MCP is a common way to give AI agents tools. For Claude Code, run this in a terminal (Claude Code guide):
claude mcp add --transport http 6g-son http://localhost:8000/mcp --header "X-Agent-Name: my-agent"
8 / 10
For other clients, copy the settings from the Agents screen. Give each agent its own name, so that the simulator can tell them apart.
Then ask the agent something like: Check the 6G network, fix the worst problem you safely can, and tell me what changed.
Your own program
Send JSON to /api/tools/ followed by the tool name:
curl -X POST http://localhost:8000/api/tools/get_network_brief \ -H "Content-Type: application/json" -H "X-Agent-Name: my-agent" -d '{}'
The full reference is at http://localhost:8000/docs. A good agent repeats four calls:
1.
get_network_brief to see what is wrong and which function to use.
2.
plan_with_son to get tested actions.
3.
propose_change to send those actions with a reason.
4.
get_change, after a few seconds, to see whether it worked.
Settings, tests and benchmark
Set these before starting, in the same way as the API key above.
Setting
Default
Use
SON_SCENARIO
badconfig
First situation: steady, outage, crowd, night, newsite or badconfig
SON_MODE
guarded
advise is Ask me always, guarded is Ask me when risky, full is Run alone
SON_TICK_SECONDS
0.75
Speed. 2 slows it down and gives you about 2 minutes per approval
SON_SEED
7
Any other number gives a different network
SON_OPERATOR_KEY
local
Password for approvals, goals and settings
SON_ALLOWED_HOSTS
none
Other names or addresses the simulator may be opened under
Change SON_OPERATOR_KEY before anyone else can reach the simulator, and never give it to an agent. The browser asks for the key the first time you use a control. The simulator has no user accounts or encryption, so keep it on your own computer or a trusted network.
9 / 10
To check the installation, or to measure the agents yourself, run these in backend with the environment activated:
pytest # expect: 38 passed python -m son.benchmark --seeds 20 # rewrites the Results screen
Reload the page after a benchmark to see the new results.
Fixing common problems
What you see
What to do
uvicorn is not found
Run the activate line again in this terminal
PowerShell will not run Activate.ps1
Run Set-ExecutionPolicy -Scope Process RemoteSigned, then activate again
The address or port is already in use
Another copy is running. Stop it, or start with --port 8001 and open that address
Lost the live connection
The server stopped. Start it again, and the page reconnects by itself
Operator key needed
Enter the value of SON_OPERATOR_KEY. If you never set one, it is local
Invalid host header
Add the name or address you opened to SON_ALLOWED_HOSTS and restart
Hand over is greyed out
Set ANTHROPIC_API_KEY and restart
An agent gets blocked_by_lease
Another agent just changed that setting. Wait, or turn the built-in agents off
An agent gets rejected_by_twin
The forecast was worse. Use plan_with_son or a smaller change
Nothing moves
Select Resume
Start only one copy of the server and do not add --workers, because the network is held in memory.
10 / 10
