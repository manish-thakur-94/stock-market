/**
 * Google Apps Script — Daily Nifty 100 Paper Trading Emailer
 *
 * Setup:
 * 1. Go to https://script.google.com -> New project
 * 2. Paste this code into Code.gs
 * 3. Update DATA_JSON_URL to your GitHub Pages data.json URL
 * 4. Add a Time-driven Trigger (Triggers -> Add Trigger -> sendDailySummary -> Day timer -> 4pm-5pm IST)
 */

const RECIPIENT_EMAIL = "mansihthakur3194@gmail.com";
const DATA_JSON_URL = "https://<YOUR_GITHUB_USERNAME>.github.io/<YOUR_REPO_NAME>/data.json";

function sendDailySummary() {
  let payload;
  try {
    const resp = UrlFetchApp.fetch(DATA_JSON_URL, { muteHttpExceptions: true });
    if (resp.getResponseCode() !== 200) {
      Logger.log("Failed to fetch data.json: " + resp.getResponseCode());
      return;
    }
    payload = JSON.parse(resp.getContentText());
  } catch (err) {
    Logger.log("Error fetching data.json: " + err);
    return;
  }

  const dateStr = payload.updated_at || new Date().toISOString().slice(0, 10);
  const gainers = (payload.top_gainers || [])
    .map(g => `<li><b>${g.symbol}</b>: +${g.change_pct}% (₹${g.close})</li>`)
    .join("");
  const losers = (payload.top_losers || [])
    .map(l => `<li><b>${l.symbol}</b>: ${l.change_pct}% (₹${l.close})</li>`)
    .join("");
  const signals = (payload.signals || [])
    .map(s => `<li><b>${s.side} ${s.symbol}</b> (${s.confidence}%) — Entry ₹${s.entry} | SL ₹${s.stop_loss} | Target ₹${s.target}</li>`)
    .join("");

  const htmlBody = `
    <h2>Nifty 100 Daily Paper Trading Summary</h2>
    <p><b>Updated:</b> ${dateStr}</p>
    <h3>Top Gainers</h3>
    <ul>${gainers || "<li>No data</li>"}</ul>
    <h3>Top Losers</h3>
    <ul>${losers || "<li>No data</li>"}</ul>
    <h3>Active Trade Alerts</h3>
    <ul>${signals || "<li>No active alerts</li>"}</ul>
    <p style="color:#666;font-size:12px;">Educational paper-trading project only. No live orders placed.</p>
  `;

  MailApp.sendEmail({
    to: RECIPIENT_EMAIL,
    subject: `[Nifty 100 Paper Trader] Daily Summary — ${dateStr}`,
    htmlBody: htmlBody,
  });
}

