# nat

Gives machines without external addresses outbound internet access.

- **Inputs:** `project_id`, `network_id` and `regions`.
- **Output:** `regions`.
- **Security:** nothing can connect inwards through it. Dropped connections are logged.
- **Needs:** the network must have an internet route.
- **Addresses:** Google picks them and they can change. Services that allow only fixed addresses need reserved ones, which this module does not offer yet. Switching later interrupts connections.
- **Cost:** each region is charged separately, plus traffic.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
