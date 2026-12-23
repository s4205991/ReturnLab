# ReturnLab

Nguyễn Minh Đức · S4205991

ReturnLab is a local Python and SQLite demo of e-commerce returns. Customers can only access their own orders. Reviewers can approve each return once, even when requests arrive at the same time. All payments are simulated.

## Quick start

Use Python 3.12 or 3.14. The app and tests need no extra packages. From the project folder, run

```sh
python -B app.py
```

Run the server once and keep the terminal open. Open the **same URL** in Chrome and Edge, or use a regular window and a private window. Two regular tabs in one profile share a login. Each account has a one-time code that expires after 10 minutes.

1. Sign in as `linh`, select **Home**, open order **101** and request a return.
2. Sign in as `reviewer`, select **Home** and open **101** under **Pending returns**. Review the reason and select **Issue one local credit**.
3. Refresh Linh’s **Home** page to see **Credited**.

Other customers are `minh`, `nhi` and `yen`. Press `Ctrl+C` to stop. Each run creates a separate database with 24 sample orders and new codes. If the browser reports `ERR_CONNECTION_REFUSED`, check that the server is running and use the URL from the current terminal. The port can change on restart.

## Tests and payment recovery

Run the test suite and the offline recovery simulation separately.

```sh
python -B -m unittest -v
python -B -m returnlab.payments.settlement --trials 12
```

See the [OWASP Threat Dragon model](model/ReturnLab_Threat_Dragon.json) and [STRIDE risk register](model/register.csv) for the security analysis.
