---
config:
  flowchart:
    curve: linear
---

graph TD;
**start**([<p>__start__</p>]):::first
agent(agent)
tools(tools)
**end**([<p>__end__</p>]):::last
**start** --> agent;
agent -.-> **end**;
agent -.-> tools;
tools --> agent;
classDef default fill:#f2f0ff,line-height:1.2
classDef first fill-opacity:0
classDef last fill:#bfb6fc

---

config:
flowchart:
curve: linear

---

graph TD;
**start**([<p>__start__</p>]):::first
model(model)
tools(tools<hr/><small><em>**tools = find_customer</em></small>)
**end**([<p>**end**</p>]):::last
**start** --> model;
model -.-> **end\_\_;
model -.-> tools;
tools -.-> model;
classDef default fill:#f2f0ff,line-height:1.2
classDef first fill-opacity:0
classDef last fill:#bfb6fc
