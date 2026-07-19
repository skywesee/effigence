# Reinforcement Learning for Effigence: Where It Fits

## What We Have Now (Simplified Reward Signal)

The `comfort.py` module I just built is *implicitly* using RL — but extremely stripped down:

- **State**: `(room, temperature, occupancy, ambient_light, humidity)`
- **Action**: Brain issues a command (heater on/off, fan on/off, lights on/off)
- **Reward**: User either accepts it (silence, implicit reward +1) or overrides it (explicit penalty, reward -1)
- **Update rule**: When reward is negative (override), nudge the comfort threshold toward the observed state

This works because:
1. The reward signal is *super clean* — user's action is unambiguous (they either undo you or they don't)
2. The action space is tiny (on/off/reduce for 3 categories)
3. The state is small and low-dimensional
4. We only need to learn one thing per room: comfort boundaries

**Cost**: ~200 lines of code, no external ML library, instant inference, interpretable learned thresholds.

---

## Where Real RL Would Help (Three Scenarios)

### Scenario 1: Learn Occupancy Patterns Faster & Smarter
**Current state**: `room_patterns.json` counts "observed occupied" vs. "total" per room/hour, looks up the ratio, done.

**Problem**: 
- Takes 5+ samples before it's confident
- Doesn't understand *causality* — if the living room is always empty at 3 PM on Wednesdays, *why*? Work meeting? Nap? You could infer from the broader pattern
- Doesn't transfer knowledge (learning that the living room empties at 3 PM doesn't help predict the bedroom)

**RL approach**: 
```
State:  (room, hour, day_of_week, recent_weather, recent_occupancy_pattern)
Action: predict occupancy as a policy π(state) → [0, 1]
Reward: +1 if prediction matches actual occupancy, -1 if wrong
```

Train a small neural network or decision tree as the policy. It learns:
- Time-of-day patterns (faster convergence with fewer samples)
- Day-of-week effects (weekends vs. weekdays)
- Seasonal shifts (summer break, holidays)
- Cross-room correlations (if living room empties, bedroom usually does ~10 min later)

**Gain**: Occupancy predictions within 2-3 days vs. weeks, and they're *adaptive* to life changes.

**Cost**: Needs a real occupancy ground truth (the PIR sensor), ~500 lines, slightly slower inference.

---

### Scenario 2: Learn Dynamic Comfort (Not Static Thresholds)
**Current state**: Learned thresholds are *fixed per room*. "You want 22.6°C in the living room, period."

**Reality**: 
- Your comfort drifts based on what you're doing (cooking → want it cooler, sleeping → want it warmer)
- Your comfort drifts by season (want it 21°C in Jan, 23°C in March as outside warms)
- Your comfort drifts by time of day (morning → want it warmer to wake up, evening → settle in, night → cooler)
- Your comfort drifts by recent history (came in from cold outside → want it warmer, sweating from exercise → want it cooler)

**RL approach**:
```
State: (room, temperature, activity_level, time_of_day, season, recent_temps, humidity, what_user_is_wearing)
Action: heater on / off
Reward: negative if user overrides, positive if they don't + bonus for low bill
```

This is a proper **Markov Decision Process**. Train an agent (Q-learning, policy gradient, actor-critic) to predict:
- When comfort-seeking will save energy vs. waste it
- How to balance comfort against cost / CO₂
- How long to wait before trying again (if user keeps undoing, back off gracefully)

**Gain**: 
- Comfort that adapts to *everything*, not just room temperature
- Can trade off against other goals (cost, CO₂) dynamically
- Learns to *predict* you'll want heat before you ask (proactive)
- Robust to new situations (the RL agent generalizes, fixed thresholds don't)

**Cost**: Needs 2-3 weeks of real usage data to train well, ~1000 lines, maybe 10-50ms inference (still fast), harder to explain decisions to users.

---

### Scenario 3: Multi-Objective Optimization (Comfort vs. Cost vs. CO₂)
**Current state**: The brain makes binary on/off decisions with no tradeoff logic. "You're cold? Heater ON." No consideration of: is this peak tariff? Is the bill going to overshoot? Is this a high-CO₂ hour?

**RL approach**:
```
State: (temp, humidity, occupancy, bill_so_far, month_remaining, peak_hour, weather_forecast, co2_factor)
Action: heater on / off / reduce / defer (wait 10 min)
Reward: -1 if user overrides
        +user_comfort_weight * comfort_achieved
        -cost_weight * rupees_this_hour
        -co2_weight * kg_co2_this_hour
```

Train a multi-objective RL agent. Users can adjust the weights (priority comfort vs. priority savings), and the agent learns *their* preference tradeoff.

**Gain**:
- Learns to defer non-essential heating to off-peak hours automatically
- Learns to preheat before peak tariff hours end
- Learns which rooms to sacrifice comfort in (guest room vs. bedroom)
- Adapts to changing tariffs (real-time pricing)

**Cost**: Complex state space, needs real cost data + weather forecast API, ~2000 lines, potential for the agent to learn perverse solutions ("let the house freeze to save money"), needs reward function tuning.

---

## Should You Use RL? Decision Tree

```
Does your system have these properties?
├─ Small state space (< 50 dims)? 
│  ├─ Yes, simple reward?
│  │  └─→ Stick with comfort.py (what you have now)
│  └─ No
│     └─→ RL makes sense
├─ Complex multi-step dependencies?
│  ├─ Yes (tariff → planning → action → bill → regret)
│  │  └─→ RL is the right tool
│  └─ No (state → action → immediate feedback)
│     └─→ Still works, might not need RL
├─ Sparse or delayed reward?
│  ├─ Yes (user overrides are rare, bill comes monthly)
│  │  └─→ RL required
│  └─ No (immediate feedback, every read)
│     └─→ comfort.py is simpler
└─ Users change goals dynamically?
   ├─ Yes (comfort weight shifts season-to-season)
   │  └─→ RL's multi-objective framework is built for this
   └─ No
      └─→ Fixed rules work fine
```

**For Effigence right now:**
- Comfort learning → comfort.py ✅ (what's built)
- Occupancy prediction → RL would help but not critical
- Cost/CO₂ tradeoffs → RL useful but not urgent
- Dynamic activity-based comfort → RL shines here

---

## Three Specific RL Approaches for Effigence

### Option A: Q-Learning (Simplest)
- Learn value of state-action pairs: Q(state, action) = expected future reward
- Off-policy (learn from user overrides without controlling them)
- Tabular or function approximation (small NN)
- Pros: Proven, stable, sample-efficient
- Cons: Can struggle with large state spaces, requires careful hypertuning

```python
# Pseudocode
for reading in sensor_stream:
    state = (room, temp, occupancy, hour)
    action = brain_decision(state)
    reward = 0
    if user_override(action):
        reward = -10
    elif no_override_and_silent:
        reward = +1
    
    Q[state, action] = Q[state, action] + α * (reward + γ * max Q[state', :] - Q[state, action])
```

**Fit for Effigence**: ✅ Good for occupancy & comfort. State space is manageable (~100-200 states).

---

### Option B: Policy Gradient (More Flexible)
- Learn a policy π(action | state) directly
- Better for continuous outputs (e.g., "preheat to 23.1°C")
- On-policy (needs data from the current policy)
- Pros: Works well with large state spaces, better for stochastic policies
- Cons: Higher variance, needs more data

```python
# Pseudocode - REINFORCE
for episode in episodes:
    state = initial_state
    log_probs = []
    rewards = []
    while not done:
        action_dist = policy(state)
        action = sample(action_dist)
        log_probs.append(log(action_dist[action]))
        
        new_state, reward = environment(action)
        rewards.append(reward)
        
        state = new_state
    
    for t in range(len(rewards)):
        G = sum(γ^i * rewards[t+i])
        loss += -log_probs[t] * G
    
    backprop(loss)
```

**Fit for Effigence**: ✅ Good for "learn when to turn heater on *before* user is cold" (proactive).

---

### Option C: Actor-Critic (Best for Online Learning)
- Learn both a policy (actor) and value estimate (critic)
- Critic estimates "how good is this state?" to reduce variance
- On-policy, but more stable than pure policy gradient
- Pros: Sample-efficient, stable, handles continuous actions well
- Cons: More complex code, needs two networks

```python
# Pseudocode - A3C style
for reading in sensor_stream:
    state = encode(reading)
    action, log_prob = actor(state)
    value_est = critic(state)
    
    apply(action)  # let the brain execute
    
    reward = observe_result()  # did user override? bill change?
    next_state = encode(next_reading)
    next_value = critic(next_state)
    
    td_error = reward + γ * next_value - value_est
    actor_loss = -log_prob * td_error
    critic_loss = td_error^2
    
    backprop(actor_loss + critic_loss)
```

**Fit for Effigence**: ✅✅ Best choice if you want to learn comfort + occupancy + cost tradeoffs together.

---

## Concrete Recommendation: Hybrid Approach

Don't replace `comfort.py` — *extend* it with RL for the hard parts:

### Phase 1 (Now): comfort.py ✅
- Learns static per-room comfort thresholds from overrides
- Takes 1-2 weeks to converge

### Phase 2 (Month 2): Add Q-Learning Occupancy
```
State: (room, hour, day_of_week)
Action: predict occupancy (0.0 to 1.0)
Learn faster, transfer across rooms
```

### Phase 3 (Month 3): Actor-Critic for Dynamic Comfort
```
State: (temp, humidity, occupancy, time_of_day, season, recent_activity)
Action: heater on/off (learned from overrides, but context-aware)
Learn comfort as a function of what you're doing, not just the room
```

### Phase 4 (Future): Multi-Objective RL
```
State: (all above + bill_so_far + peak_hour + co2_factor + weather_forecast)
Action: heater on/off/reduce/defer + which rooms to sacrifice
Reward: user_comfort - cost_weight * rupees - co2_weight * emissions
Learn the user's actual priority tradeoff
```

---

## Implementation Notes

### Libraries
- **Small/offline**: sklearn, no RL framework needed
- **Medium/research**: `stable-baselines3` (industry-standard, built on PyTorch)
- **Large/production**: Custom PyTorch or TensorFlow (full control, heavier)

### Data Requirements
- **comfort.py**: works immediately, improves with each override (~10 needed per room)
- **Q-learning**: needs ~500 state-action samples to get good (~2-3 weeks real usage)
- **Actor-critic**: needs ~1000-2000 episodes (~1-2 months real usage)

### Safety
The brain is currently *rule-based* (if cold, heat). RL agents can learn perverse solutions:
- Q-learning might learn "always defer heating to save money" (leaves user cold)
- Actor-critic might learn "preemptively blast AC to drop CO₂ score" (wastes energy)

**Guard**: Always keep a "rule override" layer. If the user is cold AND the learned policy says "don't heat," the rules win.

---

## TL;DR: Should You Use RL for Effigence?

| Goal | Current Tool | RL Alternative | Worth It? |
|---|---|---|---|
| Learn comfort thresholds | comfort.py | Q-learning | No (comfort.py is simpler + interpretable) |
| Learn occupancy patterns | room_patterns.json (count) | Q-learning or policy | **Yes** (2x faster, smarter) |
| Learn activity-based comfort | Not possible yet | Actor-critic | **Yes** (unlocks major feature) |
| Multi-goal tradeoff (cost/CO₂) | Simple rules | Multi-objective RL | **Yes** (enables dynamic tariffs) |
| Proactive heating (predict cold before it happens) | Not possible yet | Policy gradient | **Yes** (major comfort win) |

**My take**: Implement comfort.py (done ✅), collect 2 weeks of real data, then add Q-learning for occupancy. That's the 80/20. Actor-critic for activity-aware comfort is the "nice to have" that turns this from "smart" to "feels like it knows me."

The key insight: RL isn't about *replacing* the rule engine; it's about learning the *parameters* of your rules from data the user feeds you every day through their overrides and silence.
