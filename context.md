# Omank context

Background for contributors and coding agents: what Omank is for, the words it uses, and where it is going. For how it works, read [architecture.md](./architecture.md).

## Purpose

Teaching a robot by demonstration usually means joining separate tools for recording, dataset cleanup, training, model conversion and control. Omank puts those steps in one application, with a Python library underneath for work that needs code.

It is for people with a robot arm or a robot dataset and a single workstation. It is not a multi-user service or a certified robot safety system.

## Naming

The product and its packages are called Omank. The Python import name is `physicalai`, because the external `physicalai` runtime and existing robot plugins share that namespace. Third-party credits are in [NOTICE](./NOTICE).

## Terms

| Term           | Meaning                                                             |
| -------------- | ------------------------------------------------------------------- |
| Project        | Top-level workspace that groups everything below                    |
| Environment    | A workcell: robots and cameras used together                        |
| Follower       | The robot that performs the task                                    |
| Leader         | The device a person moves to control the follower                   |
| Teleoperation  | Driving the follower from the leader                                |
| Episode        | One recorded demonstration                                          |
| Snapshot       | A frozen copy of a dataset that a training run used                 |
| Policy         | A model that maps observations to robot actions                     |
| Action chunk   | Several future actions predicted at once                            |
| VLA            | Vision-language-action policy: images and an instruction to actions |
| Export         | A trained policy converted for a runtime such as OpenVINO           |
| Dataset replay | Playing a recording in place of a robot; open-loop                  |
| Open-loop      | Actions do not affect the next observation                          |
| Closed-loop    | Actions change the world, and the policy sees the result            |

## Roadmap

In priority order:

1. **MuJoCo sessions.** Policy actions move a simulated robot and the policy sees the result, starting with SO-101.
2. **Evaluation page.** Run a model several times and compare success rate, speed and video across versions.
3. **Dataset quality checks.** Flag frozen cameras, dropped frames and jerky motion before training.
4. **Correct and retrain.** Take over when a policy fails, save the correction and train on it.
5. **Unitree hardware driver.** Only after simulated sessions work, with joint limits, a watchdog and an emergency stop.
