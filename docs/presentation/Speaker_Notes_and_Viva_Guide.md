# Soft Route-Based Ridesharing for Last-Mile — Speaker Script & Viva Guide (30-Minute Talk)

**Deck:** [`GCT_LM_Presentation.pdf`](file:///c:/Users/Vignan/Documents/SUMO_LMC/docs/presentation/GCT_LM_Presentation.pdf)  
**Date:** 07 December 2026 $\cdot$ **Guide:** Prof. Manish Chaturvedi  
**Target Duration:** ~26.5 minutes speaking (leaving ~3.5 minutes for questions inside a 30-minute slot)

---

## 1. Pacing Cheat-Sheet (30-Minute Arc)

| Slide(s) | Section | Target Time | Cumulative |
| :---: | :--- | :---: | :---: |
| **1–2** | Title & Outline | 1.5 min | 1.5 min |
| **3–7** | Section 01: Project Overview, TopoScan Baseline & Data Prep | 6.5 min | 8.0 min |
| **8–11** | Section 02: GCT-LM Model, Circular Time & Adjacency Mask | 6.0 min | 14.0 min |
| **12–15** | Section 03: Beam Search, Coverage Tiers, Transfer Graph & SUMO Dispatch | 5.5 min | 19.5 min |
| **16–20** | Section 04: Same-Data Comparison, 24-Hr SUMO Comparison & Campaigns 2–5 | 4.5 min | 24.0 min |
| **21–23** | Full-Demand Manhattan Simulations (Tue & Sat) & Closing | 2.5 min | 26.5 min |
| **B1–B4** | Backup Slides (Parameters, Coverage Trade-Off, Limitations, System Cost Formulae) | — | — |

---

## 2. Slide-by-Slide Speaking Script (Plain English)

### Slide 1 — Title Slide (~45 sec)
> "Good morning everyone. I am Viswa Vignan, and today I'm presenting our work done under the guidance of **Prof. Manish Chaturvedi** on **Soft Route-Based Ridesharing for Last-Mile**—focusing on **Corridor Discovery using a Graph-Constrained Trajectory Model (GCT-LM) and Transfer Graphs**."

### Slide 2 — Presentation Outline (~45 sec)
> "Over the next 30 minutes, I'll start with an overview of soft-route ridesharing and how our city data is prepared, then examine the **TopoScan** baseline and why its routes fragment. From there, I'll walk through **GCT-LM**, our **Layer-2 Transfer Graph**, and how corridors drive live SUMO dispatch—before closing with 60 simulation runs scaling up to full Manhattan taxi demand."

### Slide 3–4 — Section 01 Divider & Project Overview (1/2) (~1.5 min)
> "Before diving into algorithms, here is what the overall project does in simple terms. Urban last-mile mobility sits between two extremes: fixed buses and metro lines carry many riders efficiently, but their routes are rigid and miss shifting demand; door-to-door taxis are flexible, but vehicles waste time zig-zagging down side streets with roughly one rider onboard.  
> Our project creates a middle ground using **Soft Routes**—virtual bus corridors drawn dynamically over Manhattan's busiest avenues and updated every 30 minutes to match real demand.  
> From a passenger's perspective, it works in three steps: you walk up to 500 meters to a main avenue, hop into a shared vehicle cruising smoothly along that corridor, and walk up to 500 meters at your destination—or make one quick transfer. Vehicles stay on high-capacity avenues instead of detouring down every side street."

### Slide 5 — Project Overview (2/2): End-to-End System & Problem Statement (~1.5 min)
> "At the system level, the simulator works in three connected stages:  
> First, **Offline Corridor Discovery**—extracting 24-hour soft routes from historical trips, upgrading from TopoScan to GCT-LM.  
> Second, **Online Request Matching**—matching incoming passenger requests to a direct 1-hop corridor, a 2-hop walking transfer, or a point-to-point fallback.  
> Third, **Fleet Dispatch in SUMO**—pooling 3 to 4 riders per vehicle, balancing supply and demand ($\Omega$) along each corridor, and virtually parking idle vehicles off-road.  
> Why partition by corridors? Matching hundreds or thousands of vehicles to tens of thousands of riders city-wide scales as $\mathcal{O}(V \times P)$ and slows live dispatch. That leads directly to our problem statement: **how do we automatically find long, 100% drivable 24-hour corridors that remain intact despite 1-block detours or sparse late-night demand?**"

### Slide 6 — Baseline Method: TopoScan & Why Routes Fragment (~2 min)
> "The baseline method used earlier in this project is **TopoScan**. For each 30-minute window, TopoScan counts how many trips use each road edge, picks the busiest edge with at least $\alpha = 5$ trips, and then greedily looks immediately before and after that chain—picking the single highest-count neighbor edge. It accepts that edge *only if* at least 5 trips contain the exact unbroken sequence.  
> Look at the diagram on the right to see why this breaks: suppose 8 trips all travel from $E_1$ to $E_4$, which is clearly one strong corridor—but 4 stay on $E_2 \to E_3$ and 4 take a one-block parallel avenue $E_2' \to E_3'$. Because TopoScan demands an *exact* contiguous match, each branch drops to 4 trips—below $\alpha=5$—so the corridor gets split into ~2 km fragments. It also treats every 30-minute bin as an isolated island and makes local greedy choices without a global model of route likelihood."

### Slide 7 — Data Preparation & Road Network Filtering (~1.5 min)
> "Before training or benchmarking any corridor method, we built a strict data pipeline from **10.91 million** January 2016 NYC Yellow Taxi records.  
> First, we crop trips to Manhattan's bounding box. Next, we prune the SUMO road graph down to its **Largest Strongly Connected Component (LSCC)**—4,944 nodes and 10,137 drivable edges. Then we snap pickup and dropoff GPS points to the nearest road midpoints and reconstruct connected trajectories between 3 and 80 edges long via stratified sampling ($\le 2{,}000$ trips per slice), yielding **150,681 clean trips** partitioned into **96 temporal slices** (48 half-hour bins across Weekdays and Weekends).  
> Crucially, both TopoScan and GCT-LM train on this identical January 2016 dataset, and every live SUMO evaluation runs on **completely unseen February 9 and February 13, 2016** data—eliminating any test leakage."

### Slide 8–9 — Section 02 Divider & Modeling Trajectories as Road Sequences (~1.5 min)
> "With that clean corpus in place, how do we replace rigid exact matching? By modeling city driving as **next-edge sequence prediction**, similar to sequence prediction on text, but over a road graph.  
> Every directed road edge is a **token**. A vehicle trip is a **sequence**. Legal turns form the **valid transitions**. The time of day is the **context**. And a **Soft Route** is a high-probability corridor along Manhattan's avenues.  
> Our road vocabulary has **10,140 tokens**: 10,137 drivable LSCC roads plus `[PAD]`, `[BOS]`, and `[EOS]`. Restricting the vocabulary to the LSCC guarantees every road can reach every other road, so vehicles never get stuck in dead-end streets."

### Slide 10 — Input Embeddings & Circular Time Encoding (~2 min)
> "At every road step, GCT-LM combines four embeddings into a 256-dimensional vector: *where* the vehicle is (Edge embedding), *how far* into the trip it is (Position embedding—so Northbound isn't confused with Southbound), *weekday vs. weekend* (Day embedding), and *time of day* (Circular Time embedding).  
> Look at the **Circular Time Encoding** diagram on the right, which solves isolated time bins. Imagine taking a unit circle where the horizontal axis is $\cos\theta$ in $[-1, 1]$ and the vertical axis is $\sin\theta$, and placing all 48 half-hour bins smoothly around that circle. Because it's a circle, 23:30 sits right next to 00:00 with no discontinuity, and 03:30 AM sits right between 03:00 AM and 04:00 AM—so quiet late-night hours naturally share patterns with neighboring hours instead of collapsing."

### Slide 11 — GCT-LM Architecture & Adjacency Mask (~2.5 min — *Pause & Emphasize!*)
> "This slide shows the core GCT-LM model. The 4 combined embeddings enter a **4-layer Causal Transformer** with 8 attention heads and **8.44 million parameters**. 'Causal' means it only looks at past roads in the trip, matching how a vehicle drives forward.  
> The model outputs raw scores (logits) for all 10,140 roads. Standard sequence models can pick invalid next tokens—and if our traffic model jumps across two disconnected city blocks, the SUMO simulator throws a routing error.  
> So right before Softmax, we apply a **Topological Adjacency Mask $\mathbf{M}_{\text{topo}}$** built from the Manhattan SUMO road graph: legal outgoing turns keep their score ($+0$), and every non-connected road gets **$-\infty$**. Since $e^{-\infty} = 0$, invalid turns get **0.00% probability**—105,276 out of 105,276 generated turns are valid.  
> Training takes just **3.21 minutes** on GPU—reaching a Validation Perplexity of **1.70**, meaning out of 10,140 roads it narrows the next road down to ~1.7 likely turns—and it runs **once offline**, so live SUMO simulation only reads saved lookup tables."

### Slide 12–13 — Section 03 Divider & Corridor Extraction (~2 min)
> "Once trained, we extract full corridors using **Constrained Beam Search**. Starting from the top 60 busy origin roads in each time slice, we track 5 candidate paths in parallel up to 120 steps—enforcing connected paths, banning loops, applying length normalization $\gamma = 0.7$ so routes aren't biased short (reaching up to 6.82 km on weekdays and 6.89 km on weekends), and filtering duplicates with over 70% shared edges.  
> Next, we check trip coverage: we place virtual stops every ~250 meters and count a passenger trip as covered if their pickup is within 500m of stop $i$, dropoff is within 500m of stop $j$, and **$i < j$**—meaning pickup comes *before* dropoff along the corridor. Then a Greedy Set Cover algorithm picks the smallest set of corridors needed to hit **60%, 70%, 80%, 90%, 95%, and 100%** demand coverage."

### Slide 14 — Layer-2 Transfer Graph Between Soft Routes (~2 min)
> "On top of the soft routes, we built a **Layer-2 Transfer Graph**—representing *'soft routes as nodes, and the transfer link between them as edges.'*  
> As shown on the left, Layer 0 is the physical SUMO road network, Layer 1 is the set of GCT-LM soft routes, and Layer 2 connects those corridors with directed transfer edges wherever the downstream half of corridor $R_i$ passes within **400 meters** of the upstream half of corridor $R_j$. The transfer cost combines walking time, a 180-second transfer penalty, and expected wait time.  
> Why **walking transfers**? If two routes cross at an intersection ($0\text{ m}$), a rider steps off Vehicle 1 and boards the next oncoming Vehicle 2 asynchronously; if they are a block apart, walking takes ~2.5 minutes and keeps vehicles available to serve waiting riders rather than idling at curbs or detouring. Each incoming request is matched via 1-hop direct corridor, 2-hop transfer via Layer 2, or point-to-point fallback."

### Slide 15 — Integration with Live SUMO Dispatch (~1.5 min)
> "Before showing results, here is how those precomputed corridors govern live operations inside SUMO every 30-second step:  
> 1. **Corridor Pooling ($k=3, 4$):** Riders within 500 meters match to vehicles assigned to that corridor while vehicles stay along main avenues.  
> 2. **Supply-Demand Balance ($\Omega_k$):** The dispatcher computes $\Omega_k = \frac{D_k - S_k}{D_k + S_k}$ and tracks live match probability $P(\text{match})$, redirecting idle vehicles toward busy corridors ($\Omega_k > +0.3$).  
> 3. **Virtual Parking:** When supply exceeds demand ($\Omega_k < -0.3$) during quiet hours, excess vehicles leave active lanes into virtual parking—cutting empty cruising and congestion—with $\mathcal{O}(1)$ table lookups."

### Slide 16–17 — Section 04 Divider & Corridor Comparison (~2 min)
> "Moving to experimental results: on Slide 17 left, training and validation loss converge smoothly in 5 epochs to a validation loss of 0.53 and Perplexity of 1.70.  
> On the right, using the *exact same* clean 150,681 Jan 2016 trips so both reach 100% routability, TopoScan gets split at **2.01 km** with 49 fragmented trunks per bin, while GCT-LM discovers **4.47 km** corridors (+122.5% longer) with 43% fewer trunks—boosting direct 1-hop coverage from **36.3% to 50.0%** and 2-hop Layer-2 reach to **77.4%**."

### Slide 18 — Campaign 1: 24-Hour SUMO Comparison (~1.5 min)
> "When we plug both corridor sets into the live 24-hour SUMO simulator with 300 vehicles and capacity $k=4$ on unseen February days, GCT-LM improves every metric: across Tuesday and Saturday combined, it serves **+2,714 more riders**, eliminates **2,697 timeout rejections**, reduces in-vehicle travel time by ~40 seconds on Tuesday, and lowers total system cost by **6.3% on Tuesday** and **5.3% on Saturday**."

### Slide 19 — Campaigns 2 & 3: Dispatch Policy & Coverage Tiers (~1.5 min)
> "Next, we ran sensitivity studies across dispatch policies and coverage tiers.  
> On the left (Campaign 2), we tested a predictive dispatcher using 15-minute rolling lookahead and Boltzmann softmax, and found a clear result: with a busy 300-vehicle fleet, **Pure Reactive dispatch** served more riders because moving vehicles empty pulls supply away from riders waiting right now.  
> On the right (Campaign 3), raising coverage systematically shifts riders onto shared corridors—dropping unpooled fallback rides from **34.1% down to 14.2%** on Tuesday (and under 10% at Cov100%), while showing a trade-off between spreading vehicles thin at Cov80 and gaining transfer connectivity at Cov90."

### Slide 20 — Campaigns 4 & 5: Fleet Size & Max Subset Size (~1.5 min)
> "On Slide 20 we examine fleet scaling and passenger subset size across 24 simulations:  
> On the left (Campaign 4), expanding the fleet from 300 to 500 vehicles lifts Tuesday service from **71.4% to 92.8%** (+10,586 riders) and Saturday from **63.0% to 81.2%**, while cutting total system cost by **59.7% on Tuesday**.  
> On the right (Campaign 5), across every coverage tier from 60% to 100%, increasing the maximum pooling subset size from $k=3$ to $k=4$ adds **+800 to +2,841 completed trips**, reaching **74.4%** on Tuesday and **67.9%** on Saturday with just 300 vehicles."

### Slide 21–22 — Campaign 6: Full-Demand Manhattan Simulations (~2 min)
> "**Slide 21 (Tuesday):** Finally, we evaluated the system under identical settings (**Cov100%, subset size $k=3$, 4,000 vehicles**) against **full real Manhattan taxi demand**—325,027 requests on Tuesday. You can see in Panel 1 how completed throughput tracks both morning and evening commuter peaks, reaching **295,435 completed trips (90.9% of total requests, 91.0% of resolved)** with an 8.6-minute average wait and 2.2–2.4 average occupancy, while Virtual Parking handles the 1 AM–6 AM trough.  
> **Slide 22 (Saturday):** On Saturday—nearly **400,000 real requests (399,130)** at the exact same $k=3$ setting—our Day-Type conditioning shifts to capture the 00:00–02:00 AM nightlife spike and afternoon plateau, completing **349,482 trips (87.6% of total requests, 88.0% of resolved)** at an 8.0-minute average wait with no live neural inference cost."

### Slide 23 — Closing Slide (~30 sec)
> "To wrap up, GCT-LM turns urban corridor discovery into graph-constrained sequence generation—delivering **2.2× longer corridors**, **100% physical road continuity**, and **~91% city-scale weekday service** on unseen data. Thank you to Prof. Manish Chaturvedi for his guidance, and I'm happy to take your questions."
*(If asked about limitations or future directions, jump straight to **Backup B3**, Slide 26!)*

---

## 3. Top 10 Examiner Viva Questions & Crisp 2-Sentence Answers

1. **"How do you guarantee the neural network never outputs an illegal turn or crashes SUMO?"**  
   > "Right before Softmax, we add $-\infty$ to the raw logit of every road not physically connected to the current edge in the Manhattan SUMO road graph. Since $e^{-\infty} = 0$, non-adjacent roads have strictly 0.00% probability, giving 100% SUMO continuity across all 105,276 generated turns."

2. **"Why does Harmonic Time Embedding work better than treating 48 time bins separately?"**  
   > "We embed the 48 bins onto a $(\cos\theta, \sin\theta)$ unit circle rather than 48 isolated one-hot vectors. That places 23:30 right next to 00:00 and connects 3:30 AM smoothly to 3:00 and 4:00 AM, so quiet night hours borrow statistical patterns instead of collapsing."

3. **"Isn't running a Transformer inside SUMO way too slow for real-time dispatch?"**  
   > "GCT-LM runs completely offline—training takes 3.21 minutes once and beam search exports static corridor and overlay tables. During live simulation, SUMO only does fast $\mathcal{O}(1)$ dictionary lookups with zero neural inference overhead."

4. **"Why use a Causal Transformer instead of Word2Vec/Route2Vec or BERT?"**  
   > "Word2Vec only gives static single-edge vectors and can't generate full paths without external stitching, while BERT uses bidirectional attention that peeks at future tokens. A Causal Transformer matches the forward arrow of time in driving and generates complete corridors directly via autoregressive beam search."

5. **"Why did TopoScan also get 100% continuity in your head-to-head table?"**  
   > "Even on identical clean data, TopoScan's exact subpath matching splits corridors at 2.01 km, whereas GCT-LM extracts 4.47 km corridors and serves +2,714 more riders in SUMO."

6. **"Your training data came from Dijkstra shortest paths on OD pairs—didn't GCT-LM just learn Dijkstra?"**  
   > "Yes—it looks at shared sequences across trips. Each individual trip is shortest-path reconstructed, and 150,681 overlapping trips naturally align along busy Manhattan avenues; TopoScan breaks whenever parallel avenues split that overlap, while GCT-LM learns the smooth multi-step conditional distribution across avenues and times of day. Replacing OD-Dijkstra with raw GPS traces is noted as future work on Backup Slide B3."

7. **"What does Validation Perplexity = 1.70 actually mean?"**  
   > "Perplexity is the model's effective branching factor—out of 10,140 Manhattan road segments (and an average of ~3.2 outgoing turns per edge), GCT-LM narrows the next segment down to roughly 1.7 likely choices."

8. **"Why did Pure Reactive dispatch beat your Predictive Dispatcher in Campaign 2?"**  
   > "At 300 vehicles under ~50k–63k trips, the fleet is busy most of the time—almost every vehicle already has nearby riders. Moving idle vehicles empty toward predicted demand pulls supply away from immediate demand; predictive rebalancing helps more when fleets have idle surplus."

9. **"Why did Cov80% dip slightly on Saturday compared to Cov70% and Cov90%?"**  
   > "Moving from Cov70% (~9 corridors) to Cov80% (~12 corridors) spreads the fixed 300 vehicles across 3 extra secondary branches, slightly increasing wait times on main avenues; by Cov90%, the added corridors intersect enough that transfer links increase by 80.5%, connecting the branches into a useful transfer network."

10. **"Does GCT-LM only work on Manhattan's grid?"**  
    > "No—it is completely topology-agnostic. Road segments are arbitrary integer IDs and $\mathbf{M}_{\text{topo}}$ comes straight from the SUMO network adjacency list, so the same pipeline works on radial European cities, roundabouts, or bridge-chokepoint networks without changing a line of model code."
