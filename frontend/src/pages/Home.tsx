import { Link } from "react-router-dom";
import { Chart, Heatmap } from "../charts";
import { Logo } from "../Logo";
import { Layer } from "../ui";

// The public page. The numbers come from the house price example that the browser test runs through the real app.
const QUALITY = {
  type: "line", title: "Quality score after each cleaning step", x: "Step", min: 95, max: 100,
  categories: ["Duplicates", "Spaces", "Types", "Outliers", "Outliers", "Gaps", "Gaps", "Outliers"],
  series: [{ name: "Quality score", values: [96.2, 96.2, 98.5, 98.6, 98.7, 99.1, 100, 100] }],
};
const COLUMNS = ["area_sqft", "rooms", "age_years", "price"];
const LINKS = [[1, 0.78, 0, 0.94], [0.78, 1, 0.03, 0.83], [0, 0.03, 1, -0.21], [0.94, 0.83, -0.21, 1]];

const SERVICES = [
  ["Python notebooks", "Write code on the same data with pandas, NumPy, Matplotlib, Seaborn and scikit-learn. Each notebook runs in its own container with no internet access."],
  ["Interactive charts", "Compare columns with bar, line, scatter, box and distribution charts. Every chart can also be read as a table."],
  ["Quality rules", "A manager sets the standard, such as a lowest score or no duplicate rows. Results that miss it cannot be saved."],
  ["Scheduled imports", "New files in an S3 folder come in by themselves. A saved recipe cleans them when the Silver team opens them."],
  ["AI assistant", "Claude suggests cleaning steps and helps with code. It sees column names and statistics, never your rows, and each company chooses whether to turn it on."],
  ["Practice datasets", "Six example files and 38 guided experiments let new employees learn each layer without touching real work."],
];
const PROTECTION = [
  ["Encrypted on arrival", "Every dataset is locked with AES-256 and its own key."],
  ["Keys for named people", "The next team gets key files by email. Each one opens only for the person it was made for."],
  ["Approved before it leaves", "Gold data can be downloaded or sent to S3 only after a manager says yes."],
  ["Recorded on your own blockchain", "Each project has its own chain. It holds fingerprints of what happened, never your data or keys."],
];
const RECORDS = [["Export approved", "Manager"], ["Handoff accepted", "Gold team"], ["Dataset saved", "Silver team"], ["Dataset unlocked", "Silver team"], ["Key issued", "Bronze team"]];
const ROLES = [
  ["Company admin", "Invites people and chooses who manages projects"],
  ["Manager", "Creates projects, picks the three teams, sets quality rules and approves exports"],
  ["Employee", "Works on the data in the Bronze, Silver or Gold team"],
];

const Stage = ({ n, title, text, points, children }: any) => (
  <article className="stage">
    <div><Layer n={n} /><h3>{title}</h3><p>{text}</p><ul>{points.map((p: string) => <li key={p}>{p}</li>)}</ul></div>
    <div className="card exhibit">{children}</div>
  </article>
);
const FileCard = ({ n, name, note }: { n: number; name: string; note: string }) => <div className={`file l${n}`}><b>{name}</b><span>{note}</span></div>;

export function Home() {
  return (
    <div className="home">
      <header className="hero">
        <div className="wrap">
          <nav aria-label="Main"><Logo height={40} /><a href="#how">How it works</a><a href="#services">Services</a><a href="#security">Security</a><Link className="btn" to="/sign-in">Sign in</Link></nav>
          <h1>Turn raw CSV and Excel files into data your team can trust</h1>
          <p className="lead">Three teams clean and prepare each file in turn. It stays encrypted between them, and every handoff is recorded on your own blockchain.</p>
          <div className="row"><Link className="btn primary" to="/sign-in">Sign in</Link><a className="btn ghost" href="#how">See how it works</a></div>
          <div className="journey" role="img" aria-label="Example: house_sales.csv goes from Bronze to Silver, where it becomes a cleaned table, and then to Gold, where it becomes data for a price model. It is encrypted between teams.">
            <div><h2>Bronze</h2><FileCard n={1} name="house_sales.csv" note="Raw, 924 rows" /></div>
            <i>Encrypted</i>
            <div><h2>Silver</h2><FileCard n={2} name="Houses for models" note="Cleaned in 8 steps, quality 100" /></div>
            <i>Encrypted</i>
            <div><h2>Gold</h2><FileCard n={3} name="price_model_data" note="Ready for linear regression" /></div>
          </div>
        </div>
      </header>

      <main>
        <section id="how" className="wrap">
          <h2>How it works</h2>
          <p className="intro">Each project moves through three layers. This example follows one file of house sales.</p>
          <Stage n={1} title="Bring the data in" text="The Bronze team uploads a CSV or Excel file, or picks one from Amazon S3." points={["Encrypted as soon as it arrives", "Key files go to the Silver team automatically"]}>
            <h4>Raw data</h4>
            <table><tbody>
              <tr><td><b>house_sales.csv</b><br /><span className="muted">Uploaded by Bala, Bronze team</span></td><td><span className="badge good">Encrypted</span></td></tr>
              <tr><td><b>february.csv</b><br /><span className="muted">Imported from S3 on schedule</span></td><td><span className="badge good">Encrypted</span></td></tr>
            </tbody></table>
          </Stage>
          <Stage n={2} title="Clean it and see it improve" text="The Silver team opens the file and fixes it with ready-made filters or Python." points={["22 filters for duplicates, gaps, outliers, formats and more", "Preview every change, and undo any step", "Save the steps as a recipe for the next file"]}>
            <Chart spec={QUALITY} />
          </Stage>
          <Stage n={3} title="Prepare it for a model" text="The Gold team picks what to predict. EnhanceX compares the columns and suggests the best sets for linear or logistic regression." points={["Correlation matrix, Select K Best, Lasso and RFE", "Warns when a column gives the answer away", "Send the result to S3 or download it"]}>
            <Heatmap title="How the columns relate" columns={COLUMNS} matrix={LINKS} />
          </Stage>
        </section>

        <section id="services" className="band"><div className="wrap">
          <h2>Services for every team</h2>
          <dl className="services">{SERVICES.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </div></section>

        <section id="security" className="wrap">
          <h2>Protected at every handoff</h2>
          <div className="stage">
            <dl className="protection">{PROTECTION.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
            <div className="card exhibit"><h4>Project history</h4>
              <table><tbody>{RECORDS.map(([what, who]) => <tr key={what}><td><b>{what}</b><br /><span className="muted">{who}</span></td><td><span className="badge good">On blockchain</span></td></tr>)}</tbody></table>
              <p className="muted">One click compares the database, the files and the blockchain, and shows anything that was changed.</p></div>
          </div>
        </section>

        <section className="band"><div className="wrap">
          <h2>Everyone sees only their part</h2>
          <table className="roles"><tbody>{ROLES.map(([who, what]) => <tr key={who}><th scope="row">{who}</th><td>{what}</td></tr>)}</tbody></table>
        </div></section>
      </main>

      <footer><div className="wrap row between"><Logo height={34} /><p>Accounts are by invitation. Ask your company admin for yours.</p><Link className="btn primary" to="/sign-in">Sign in</Link></div></footer>
    </div>
  );
}
