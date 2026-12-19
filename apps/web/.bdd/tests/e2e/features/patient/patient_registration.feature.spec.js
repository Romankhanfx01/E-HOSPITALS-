// Generated from: e2e\features\patient\patient_registration.feature
import { test } from "playwright-bdd";

test.describe('Patient search and registration screen', () => {

  test('Duplicate warning appears before a new MRN is created', { tag: ['@REC-001', '@REC-002', '@screen-REC-01', '@phase-1'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('an existing patient with the same CNIC', null, { page }); 
    await When('the receptionist searches and then starts a new registration', null, { page }); 
    await Then('potential matches are shown with minimum identifiers', null, { page }); 
    await And('the duplicate warning must be resolved before saving', null, { page }); 
  });

  test('Registration produces a patient card', { tag: ['@REC-001', '@REC-002', '@screen-REC-01', '@phase-1'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('no duplicate match after search', null, { page }); 
    await When('the receptionist completes registration', null, { page }); 
    await Then('the generated MRN is displayed', null, { page }); 
    await And('a patient card with MRN barcode can be printed', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\patient\\patient_registration.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@REC-001","@REC-002","@screen-REC-01","@phase-1"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given an existing patient with the same CNIC","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the receptionist searches and then starts a new registration","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then potential matches are shown with minimum identifiers","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And the duplicate warning must be resolved before saving","stepMatchArguments":[]}]},
  {"pwTestLine":13,"pickleLine":12,"tags":["@REC-001","@REC-002","@screen-REC-01","@phase-1"],"steps":[{"pwStepLine":14,"gherkinStepLine":13,"keywordType":"Context","textWithKeyword":"Given no duplicate match after search","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":14,"keywordType":"Action","textWithKeyword":"When the receptionist completes registration","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":15,"keywordType":"Outcome","textWithKeyword":"Then the generated MRN is displayed","stepMatchArguments":[]},{"pwStepLine":17,"gherkinStepLine":16,"keywordType":"Outcome","textWithKeyword":"And a patient card with MRN barcode can be printed","stepMatchArguments":[]}]},
]; // bdd-data-end