// Receiving data from the template. Instructions from: https://adamj.eu/tech/
// 2022/10/06/how-to-safely-pass-data-to-javascript-in-a-django-template/
const courseData = document.currentScript
  ? JSON.parse(document.currentScript.nextElementSibling.textContent)
  : {};

// Lazy getters for DOM elements
const getStickyFeeRow = () => document.getElementById("sticky-fee-row");
const getFinalFeeDisplay = () => document.getElementById("final-fee-display");
const getFinalFeeInfo = () => document.getElementById("final-fee-info");
const getEntireCourseWithoutDanPreparation = () => document.getElementById("entire-course-without-dan-preparation");
const getEntireCourse = () => document.getElementById("entire-course");
const getSessionCheckboxes = () => document.querySelectorAll('#id_selected_sessions input[type="checkbox"]');
const getRegularSessionCheckboxes = () => document.querySelectorAll('#id_selected_sessions input[type="checkbox"][data-dan-preparation="False"]');
const getSpecialSessionCheckboxes = () => document.querySelectorAll('#id_selected_sessions input[type="checkbox"][data-dan-preparation="True"]');
const getAcceptTermsCheckbox = () => document.getElementById("id_accept_terms");
const getSubmitButton = () => document.getElementById("submit-button");
const getSessionMsg = () => document.getElementById("session-validation-msg");
const getTermsMsg = () => document.getElementById("terms-validation-msg");
const getGradeSelect = () => document.getElementById("id_grade");
const getExamCheckbox = () => document.getElementById("id_exam");
const getDiscountCheckbox = () => document.getElementById("id_discount");
const getDanMemberCheckbox = () => document.getElementById("id_dan_member");
const getPaymentMethodSelect = () => document.getElementById("id_payment_method");
const getDojoSelect = () => document.getElementById("id_dojo");
const getOtherDojoDiv = () => document.getElementById("div_id_other_dojo");
const getOtherDojoInput = () => document.getElementById("id_other_dojo");
const getAccommodationSelect = () => document.getElementById("id_accommodation_option");
const getFormErrors = () => document.getElementById("form-errors");

function updateEntireCourseWithoutDanPreparation() {
  const entireCourseWithoutDanPreparation = getEntireCourseWithoutDanPreparation();
  const regularSessionCheckboxes = getRegularSessionCheckboxes();
  const specialSessionCheckboxes = getSpecialSessionCheckboxes();

  // Check if all regular sessions are selected and no special sessions
  const allRegularChecked = Array.from(regularSessionCheckboxes).every(
    (cb) => cb.checked,
  );
  const anySpecialChecked = Array.from(specialSessionCheckboxes).some(
    (cb) => cb.checked,
  );
  if (entireCourseWithoutDanPreparation) {
    entireCourseWithoutDanPreparation.checked =
      allRegularChecked && !anySpecialChecked;
  }
}

function updateEntireCourse() {
  const entireCourse = getEntireCourse();
  const sessionCheckboxes = getSessionCheckboxes();

  if (entireCourse) {
    // Check if all sessions are selected
    const allChecked = Array.from(sessionCheckboxes).every(
      (cb) => cb.checked,
    );
    entireCourse.checked = allChecked;
  }
}

function handleSessionCheckboxChange() {
  updateEntireCourseWithoutDanPreparation();
  updateEntireCourse();
  displayFinalFee(courseData);
  disableSubmitButton();
}

function handleEntireCourseWithoutDanPreparationChange() {
  const entireCourseWithoutDanPreparation = getEntireCourseWithoutDanPreparation();
  const regularSessionCheckboxes = getRegularSessionCheckboxes();
  const specialSessionCheckboxes = getSpecialSessionCheckboxes();
  const entireCourse = getEntireCourse();

  const isChecked = entireCourseWithoutDanPreparation?.checked;

  // Select all regular sessions, uncheck special sessions
  regularSessionCheckboxes.forEach((cb) => (cb.checked = isChecked));
  specialSessionCheckboxes.forEach((cb) => (cb.checked = false));
  if (entireCourse) {
    entireCourse.checked = false;
  }

  updateEntireCourse();
  displayFinalFee(courseData);
  disableSubmitButton();
}

function handleEntireCourseChange() {
  const entireCourse = getEntireCourse();
  const sessionCheckboxes = getSessionCheckboxes();

  const isChecked = entireCourse?.checked;

  // Select all sessions for all course types
  sessionCheckboxes.forEach((cb) => (cb.checked = isChecked));

  updateEntireCourseWithoutDanPreparation();
  displayFinalFee(courseData);
  disableSubmitButton();
}

/**
 * Query string with everything the price depends on
 */
function buildPriceQuery() {
  const params = new URLSearchParams();
  getSessionCheckboxes().forEach((cb) => {
    if (cb.checked) params.append("selected_sessions", cb.value);
  });
  const paymentMethodSelect = getPaymentMethodSelect();
  if (paymentMethodSelect?.value) {
    params.append("payment_method", paymentMethodSelect.value);
  }
  if (getDanMemberCheckbox()?.checked) params.append("dan_member", "on");
  if (getDiscountCheckbox()?.checked) params.append("discount", "on");
  const accommodationSelect = getAccommodationSelect();
  if (accommodationSelect?.value) {
    params.append("accommodation_option", accommodationSelect.value);
  }
  return params;
}

// Only the response to the latest request is shown
let latestPriceRequest = 0;

/**
 * Ask the server for the price of the current selection and show it in the
 * sticky fee row. The server calculates the fee that is stored on
 * registration, so the form never shows a different price.
 */
async function displayFinalFee(courseData) {
  const stickyFeeRow = getStickyFeeRow();
  const finalFeeDisplay = getFinalFeeDisplay();
  const finalFeeInfo = getFinalFeeInfo();
  const params = buildPriceQuery();
  const request = ++latestPriceRequest;

  const hide = () => stickyFeeRow?.classList.add("d-none");

  if (!params.has("selected_sessions") || !courseData.price_url) {
    hide();
    return null;
  }

  let price;
  try {
    const response = await fetch(`${courseData.price_url}?${params}`, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      if (request === latestPriceRequest) hide();
      return null;
    }
    price = await response.json();
  } catch (error) {
    if (request === latestPriceRequest) hide();
    return null;
  }

  if (request !== latestPriceRequest) return null;

  if (finalFeeDisplay) finalFeeDisplay.textContent = price.total.toFixed(2);
  if (finalFeeInfo) finalFeeInfo.textContent = price.label;
  stickyFeeRow?.classList.remove("d-none");
  return price;
}

/**
 * Disable submit button if validation fails
 */
function disableSubmitButton() {
  const sessionCheckboxes = getSessionCheckboxes();
  const acceptTermsCheckbox = getAcceptTermsCheckbox();
  const submitButton = getSubmitButton();
  const sessionMsg = getSessionMsg();
  const termsMsg = getTermsMsg();
  const captchaRadios = document.querySelectorAll('input[name="captcha_response"]');

  let sessionSelected = false;
  for (let checkbox of sessionCheckboxes) {
    if (checkbox.checked) {
      sessionSelected = true;
      break;
    }
  }

  let termsAccepted = acceptTermsCheckbox?.checked;

  // Check if CAPTCHA is selected (only if CAPTCHA exists on the page - i.e., for guest users)
  let captchaSelected = true;  // Default to true for authenticated users
  if (captchaRadios.length > 0) {
    captchaSelected = Array.from(captchaRadios).some(radio => radio.checked);
  }

  if (sessionMsg) {
    sessionMsg.style.display = sessionSelected ? "none" : "inline";
  }
  if (termsMsg) {
    termsMsg.style.display = termsAccepted ? "none" : "inline";
  }
  if (submitButton) {
    if (sessionSelected && termsAccepted && captchaSelected) {
      submitButton.classList.remove("disabled");
      submitButton.disabled = false;
    } else {
      submitButton.classList.add("disabled");
      submitButton.disabled = true;
    }
  }
}

function checkGrade() {
  const gradeSelect = getGradeSelect();
  const examCheckbox = getExamCheckbox();

  if (gradeSelect && examCheckbox) {
    if (parseInt(gradeSelect.value) >= 6) {
      examCheckbox.checked = false;
      examCheckbox.disabled = true;
    } else {
      examCheckbox.disabled = false;
    }
  }
}

function checkDojo() {
  const dojoSelect = getDojoSelect();
  const otherDojoDiv = getOtherDojoDiv();
  const otherDojoInput = getOtherDojoInput();

  if (dojoSelect && otherDojoDiv) {
    if (dojoSelect.value != "other") {
      otherDojoDiv.style.display = "none";
      if (otherDojoInput) {
        otherDojoInput.value = "Other Dojo";
      }
    } else {
      otherDojoDiv.style.display = "block";
      if (otherDojoInput) {
        otherDojoInput.value = "";
      }
    }
  }
}

function scrollToFormErrors() {
  const formErrors = getFormErrors();
  if (formErrors) {
    formErrors.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

// Event listener setup
document.addEventListener("DOMContentLoaded", function () {
  const sessionCheckboxes = getSessionCheckboxes();
  const entireCourseWithoutDanPreparation = getEntireCourseWithoutDanPreparation();
  const entireCourse = getEntireCourse();
  const discountCheckbox = getDiscountCheckbox();
  const danMemberCheckbox = getDanMemberCheckbox();
  const acceptTermsCheckbox = getAcceptTermsCheckbox();
  const gradeSelect = getGradeSelect();
  const dojoSelect = getDojoSelect();
  const paymentMethodSelect = getPaymentMethodSelect();
  const accommodationSelect = getAccommodationSelect();

  sessionCheckboxes.forEach((cb) =>
    cb.addEventListener("change", handleSessionCheckboxChange),
  );

  if (entireCourseWithoutDanPreparation) {
    entireCourseWithoutDanPreparation.addEventListener(
      "change",
      handleEntireCourseWithoutDanPreparationChange,
    );
  }

  if (entireCourse) {
    entireCourse.addEventListener("change", handleEntireCourseChange);
  }

  if (discountCheckbox) {
    discountCheckbox.addEventListener("change", () =>
      displayFinalFee(courseData),
    );
  }

  if (danMemberCheckbox) {
    danMemberCheckbox.addEventListener("change", () =>
      displayFinalFee(courseData),
    );
  }

  if (acceptTermsCheckbox) {
    acceptTermsCheckbox.addEventListener("click", disableSubmitButton);
  }

  if (gradeSelect) {
    gradeSelect.addEventListener("change", checkGrade);
  }

  if (dojoSelect) {
    dojoSelect.addEventListener("change", checkDojo);
  }

  if (paymentMethodSelect) {
    paymentMethodSelect.addEventListener("change", () =>
      displayFinalFee(courseData),
    );
  }

  if (accommodationSelect) {
    accommodationSelect.addEventListener("change", () =>
      displayFinalFee(courseData),
    );
  }

  // Add event listeners to CAPTCHA radio buttons (for guest users)
  const captchaRadios = document.querySelectorAll('input[name="captcha_response"]');
  captchaRadios.forEach((radio) => {
    radio.addEventListener("change", disableSubmitButton);
  });

  // Initial checks:
  checkDojo();
  updateEntireCourseWithoutDanPreparation();
  updateEntireCourse();
  displayFinalFee(courseData);
  disableSubmitButton();
  scrollToFormErrors();
});

// Wrapper functions for backward compatibility with tests
function checkSessionCheckboxes() {
  const entireCourse = getEntireCourse();
  const sessionCheckboxes = getSessionCheckboxes();
  const isChecked = entireCourse?.checked;
  sessionCheckboxes.forEach((cb) => (cb.checked = isChecked));
}

function checkEntireCourseCheckbox() {
  return updateEntireCourse();
}

// Expose functions and elements for testing
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    handleSessionCheckboxChange,
    handleEntireCourseWithoutDanPreparationChange,
    handleEntireCourseChange,
    updateEntireCourseWithoutDanPreparation,
    updateEntireCourse,
    buildPriceQuery,
    displayFinalFee,
    disableSubmitButton,
    checkSessionCheckboxes,
    checkEntireCourseCheckbox,
    // Element getters for tests
    get entireCourseCheckbox() { return getEntireCourse(); },
    get finalFeeDisplay() { return getFinalFeeDisplay(); },
    get specialSessionCheckboxes() { return getSpecialSessionCheckboxes(); },
    get sessionCheckboxes() { return getSessionCheckboxes(); },
    get acceptTermsCheckbox() { return getAcceptTermsCheckbox(); },
    get submitButton() { return getSubmitButton(); },
    get sessionMsg() { return getSessionMsg(); },
    get termsMsg() { return getTermsMsg(); },
  };
}
