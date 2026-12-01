let source;
const courseData = { price_url: "/course-price/test-course/" };

function mockPriceResponse(price, ok = true) {
  global.fetch = jest.fn().mockResolvedValue({
    ok,
    json: async () => price,
  });
}

describe("Registration form tests", () => {
  beforeAll(() => {
    document.body.innerHTML = `
      <input type="checkbox" id="entire-course">
      <input type="checkbox" id="entire-course-without-dan-preparation">
      <div id="id_selected_sessions">
        <input type="checkbox" id="checkbox1" value="1" data-dan-preparation="False" data-date="2024-01-01">
        <input type="checkbox" id="checkbox2" value="2" data-dan-preparation="False" data-date="2024-01-01">
      </div>
      <select id="id_payment_method"><option value="0" selected>Bank</option><option value="1">Cash</option></select>
      <input type="checkbox" id="id_dan_member">
      <div id="sticky-fee-row" class="d-none"></div>
      <div id="final-fee-info"></div>
      <input type="checkbox" id="id_accept_terms">
      <button id="submit-button"></button>
      <div id="final-fee-display"></div>
      <span id="session-validation-msg"></span>
      <span id="terms-validation-msg"></span>
    `;
    // Only import the functions, after creating the dom elements.
    // This was a tough one to debug ...
    source = require("../../static/js/registration_form");
  });

  describe("Checkbox sync", () => {
    test("session checkboxes are checked when entire course checkbox is checked", () => {
      checkbox1.checked = checkbox2.checked = false;
      source.entireCourseCheckbox.checked = true;
      source.checkSessionCheckboxes();
      expect(checkbox1.checked).toBe(true);
      expect(checkbox2.checked).toBe(true);
    });

    test("session checkboxes are unckhecked when entire course checkbox is unchecked", () => {
      checkbox1.checked = checkbox2.checked = true;
      source.entireCourseCheckbox.checked = false;
      source.checkSessionCheckboxes();
      expect(checkbox1.checked).toBe(false);
      expect(checkbox2.checked).toBe(false);
    });

    test("Entire course checkbox is checked when all session checkboxes are checked", () => {
      checkbox1.checked = checkbox2.checked = true;
      source.checkEntireCourseCheckbox();
      expect(source.entireCourseCheckbox.checked).toBe(true);
    });

    test("Entire course checkbox is unchecked when a session checkboxes is unchecked", () => {
      source.entireCourseCheckbox.checked = true;
      checkbox1.checked = false;
      checkbox2.checked = true;
      source.checkEntireCourseCheckbox();
      expect(source.entireCourseCheckbox.checked).toBe(false);
    });
  });

  describe("Final fee from the server", () => {
    test("Price query contains the selected sessions and payment details", () => {
      checkbox1.checked = true;
      checkbox2.checked = false;
      document.getElementById("id_dan_member").checked = true;
      const query = source.buildPriceQuery().toString();
      expect(query).toBe("selected_sessions=1&payment_method=0&dan_member=on");
      document.getElementById("id_dan_member").checked = false;
    });

    test("Fee row shows the price returned by the server", async () => {
      mockPriceResponse({ total: 50, label: "Entire Course" });
      checkbox1.checked = checkbox2.checked = true;
      await source.displayFinalFee(courseData);
      expect(fetch).toHaveBeenCalledWith(
        "/course-price/test-course/?selected_sessions=1&selected_sessions=2&payment_method=0",
        expect.anything(),
      );
      expect(source.finalFeeDisplay.textContent).toBe("50.00");
      expect(document.getElementById("final-fee-info").textContent).toBe("Entire Course");
      expect(document.getElementById("sticky-fee-row").classList.contains("d-none")).toBe(false);
    });

    test("Fee row is hidden without selected sessions", async () => {
      mockPriceResponse({ total: 10, label: "Single Session" });
      checkbox1.checked = checkbox2.checked = false;
      await source.displayFinalFee(courseData);
      expect(fetch).not.toHaveBeenCalled();
      expect(document.getElementById("sticky-fee-row").classList.contains("d-none")).toBe(true);
    });

    test("Fee row is hidden if the server returns an error", async () => {
      mockPriceResponse({ error: "no price" }, false);
      checkbox1.checked = true;
      await source.displayFinalFee(courseData);
      expect(document.getElementById("sticky-fee-row").classList.contains("d-none")).toBe(true);
    });
  });

  describe("Disable Submit button", () => {
    test("Submit button is disabled if no sessions are selected", () => {
      checkbox1.checked = checkbox2.checked = source.entireCourseCheckbox = false;
      source.disableSubmitButton();
      expect(source.submitButton.classList.contains("disabled")).toBe(true);
    });

    test("Submit button is disabled if accept terms checkbox is not checked", () => {
      source.acceptTermsCheckbox.checked = false;
      source.disableSubmitButton();
      expect(source.submitButton.classList.contains("disabled")).toBe(true);
    });

    test("Submit button is enabled if accept terms checkbox is checked and at least one session is selected", () => {
      checkbox1.checked = true;
      source.acceptTermsCheckbox.checked = true;
      source.disableSubmitButton();
      expect(source.submitButton.classList.contains("disabled")).toBe(false);
    });

    test("session validation messages are displayed", () => {
      checkbox1.checked = checkbox2.checked = false;
      source.disableSubmitButton();
      expect(source.sessionMsg.style.display).toBe("inline");
      checkbox1.checked = true;
      source.disableSubmitButton();
      expect(source.sessionMsg.style.display).toBe("none");
    })

    test("terms validation messages are displayed", () => {
      source.acceptTermsCheckbox.checked = false;
      source.disableSubmitButton();
      expect(source.termsMsg.style.display).toBe("inline");
      source.acceptTermsCheckbox.checked = true;
      source.disableSubmitButton();
      expect(source.termsMsg.style.display).toBe("none");
    })
  });

  describe("DAN Preparation sessions", () => {
    test("updateEntireCourseWithoutDanPreparation checks all regular sessions are selected", () => {
      const entireCourseWithoutDanPreparation = document.getElementById("entire-course-without-dan-preparation");

      // Check all regular sessions (checkbox1 and checkbox2 have data-dan-preparation="False")
      checkbox1.checked = true;
      checkbox2.checked = true;

      source.updateEntireCourseWithoutDanPreparation();
      expect(entireCourseWithoutDanPreparation.checked).toBe(true);
    });

    test("updateEntireCourse checks if all sessions selected", () => {
      const entireCourse = document.getElementById("entire-course");

      // All sessions checked
      checkbox1.checked = true;
      checkbox2.checked = true;

      source.updateEntireCourse();
      expect(entireCourse.checked).toBe(true);

      // One unchecked
      checkbox1.checked = false;
      source.updateEntireCourse();
      expect(entireCourse.checked).toBe(false);
    });
  });

});

