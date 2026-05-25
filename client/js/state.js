export const state = {
  route: "home",
  gateway: "http://127.0.0.1:8080",
  tokens: JSON.parse(localStorage.getItem("soundconnect.tokens") || "null"),
  user: JSON.parse(localStorage.getItem("soundconnect.user") || "null"),
  lastReport: null,

  save() {
    if (this.tokens) {
      localStorage.setItem("soundconnect.tokens", JSON.stringify(this.tokens));
    } else {
      localStorage.removeItem("soundconnect.tokens");
    }

    if (this.user) {
      localStorage.setItem("soundconnect.user", JSON.stringify(this.user));
    } else {
      localStorage.removeItem("soundconnect.user");
    }
  },
};
