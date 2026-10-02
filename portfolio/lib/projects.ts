export const profile = {
  name: "Shivayogi Math",
  role: "AI/ML Ops Specialist",
  tagline: "Automation Engineer building AI/ML systems that survive contact with production.",
  about:
    "Automation Engineer specializing in AI/ML Ops, with hands-on work across Python and Java " +
    "platforms. Focused on turning brittle manual operations into automated, observable systems — " +
    "from model-driven analytics to agentic tooling for on-call teams.",
  email: "muttu2244@gmail.com",
  // TODO: replace with your real LinkedIn profile URL
  linkedin: "https://www.linkedin.com/in/",
  phone: "+91 9900455663",
  location: "India",
};

export type Project = {
  slug: string;
  title: string;
  blurb: string;
  org?: string;
  period?: string;
  tags: string[];
  featured?: boolean;
  href?: string;
  links?: { label: string; href: string }[];
};

export const projects: Project[] = [
  {
    slug: "sre-nexus",
    title: "SRE Nexus — Agentic Incident Triage",
    blurb:
      "Four specialised AI agents (deployments, logs, runbooks, synthesis) turn a production alert " +
      "into a cited root-cause hypothesis with remediation commands in seconds, streamed live to a " +
      "React dashboard. Runs keyless on deterministic mock reasoning or against any " +
      "OpenAI-compatible model.",
    tags: ["Python", "FastAPI", "React", "TypeScript", "LLM Agents", "SSE", "Docker", "AWS"],
    featured: true,
    links: [
      { label: "Live demo", href: "https://sre-nexus.onrender.com" },
      { label: "Case study", href: "/projects/sre-nexus" },
      { label: "Source", href: "https://github.com/muttu2244/SRE_Nexus" },
    ],
  },
  {
    slug: "aiops-platform",
    title: "Integrated AIOPs Delivery Platform",
    org: "Kyndryl",
    blurb:
      "Developed and executed automated test suites and delivery workflows, improving IT " +
      "operations management and reducing manual toil across service deployments.",
    tags: ["Automation", "Testing", "IT Operations"],
  },
  {
    slug: "ml-projects",
    title: "ML Modelling Projects",
    blurb:
      "Employee Attrition Prediction using boosting techniques and Housing Price Prediction " +
      "with XGBoost — end-to-end feature engineering, model selection and evaluation.",
    tags: ["Machine Learning", "XGBoost", "Boosting", "Python"],
  },
  {
    slug: "dlp-ml",
    title: "Data Loss Prevention Platform",
    org: "McAfee",
    blurb:
      "Built secure data-protection platforms applying machine learning to detect and prevent " +
      "data loss while maintaining data integrity and security controls.",
    tags: ["Machine Learning", "Security", "Data Integrity"],
  },
];

export const skillGroups: { title: string; items: string[] }[] = [
  {
    title: "AI / ML",
    items: ["LLM agents", "Prompt & eval design", "XGBoost / boosting", "Model evaluation", "Python"],
  },
  {
    title: "Automation & Ops",
    items: ["Incident response", "Observability", "CI/CD", "Automated testing", "Docker"],
  },
  {
    title: "Languages",
    items: ["Python", "Java", "JavaScript", "TypeScript", "SQL"],
  },
  {
    title: "Data & Cloud",
    items: ["PostgreSQL", "Redis", "AWS", "Linux", "Git"],
  },
];

export function featuredProject(): Project {
  return projects.find((p) => p.featured) ?? projects[0];
}