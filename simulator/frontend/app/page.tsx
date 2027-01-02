import Workbench from "./workbench";

const steps = [
  { title: "Choose a scenario", detail: "Start with Flood v1, then clone it if you want to change roads, teams or incident timing." },
  { title: "Run a comparison", detail: "Choose strategies and use the same scenario and seed to compare their response." },
  { title: "Read and export results", detail: "Compare served demand and response times. Download a PDF report or export CSV and JSON." },
];

export default function Home() {
  if (process.env.NEXT_PUBLIC_SIM_HOSTED !== "1") return <Workbench />;
  return (
    <main className="landing">
      <header className="landingTop">
        <a className="accountHome" href="/">DisasterOps AI</a>
        <a className="secondary" href="/auth/sign-in">Sign in</a>
      </header>
      <section className="landingHero">
        <h1>Compare disaster response strategies</h1>
        <p>Simulate a flood response, compare how teams reach incidents, and export results for your research. Scenarios use synthetic data.</p>
        <div className="landingActions">
          <a className="primary" href="/auth/sign-up">Create an account</a>
          <a className="secondary" href="/workbench">Open workbench</a>
        </div>
      </section>
      <section className="landingGuide" aria-labelledby="how-title">
        <h2 id="how-title">How to run your first simulation</h2>
        <ol>{steps.map(step => (
          <li key={step.title}><h3>{step.title}</h3><p>{step.detail}</p></li>
        ))}</ol>
      </section>
    </main>
  );
}
