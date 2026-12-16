// Brand theme: navy + sky blue + white.
// The app's existing "slate" classes become navy and "blue" classes become sky,
// so every screen picks up the theme without rewriting its markup.
// Rebuild styles.css after changing classes (see README).
const navy = {
  50: "#f4f7fb",
  100: "#e6edf6",
  200: "#cbd8ea",
  300: "#a3b8d4",
  400: "#7590b7",
  500: "#536f99",
  600: "#3f587e",
  700: "#314566",
  800: "#233451",
  900: "#15233d",
  950: "#0b1528",
};

const sky = {
  50: "#f0f9ff",
  100: "#e0f2fe",
  200: "#bae6fd",
  300: "#7dd3fc",
  400: "#38bdf8",
  500: "#0ea5e9",
  600: "#0284c7",
  700: "#0369a1",
  800: "#075985",
  900: "#0c4a6e",
  950: "#082f49",
};

module.exports = {
  content: ["./index.html", "./app.js", "./rescue_register.html"],
  theme: {
    extend: {
      colors: { slate: navy, navy, blue: sky, sky },
    },
  },
};
