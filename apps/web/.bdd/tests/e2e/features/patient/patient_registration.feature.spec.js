// Generated from: e2e\features\patient\patient_registration.feature
import { test } from "playwright-bdd";

test.describe('Patient search and registration screen', () => {

  test('Duplicate warning appears before a new MRN is created', { tag: ['@REC-001', '@REC-002', '@screen-REC-01', '@phase-1'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('an existing patient with the same CNIC', null, { page }); 
    await When('the receptionist searches and then starts a new registration', null, { page }); 
    await Then('potential matches are shown with minimum identifiers', null, { page }); 
    await And('the duplicate warning must be resolved before saving', null, { page }); 
  });

  test('Staff completes the Phase 1 registration journey through the timeline', { tag: ['@REC-001', '@REC-002', '@screen-REC-01', '@phase-1', '@journey', '@AUTH-001'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a staff user with valid credentials', null, { page }); 
    await When('the user logs in through the login screen', null, { page }); 
    await And('the receptionist opens the patient registry', null, { page }); 
    await And('the receptionist searches and then starts a new registration', null, { page }); 
    await Then('potential matches are shown with minimum identifiers', null, { page }); 
    await When('the receptionist confirms the possible match and saves', null, { page }); 
    await Then('the patient timeline is visible', null, { page }); 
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
  {"pwTestLine":13,"pickleLine":13,"tags":["@REC-001","@REC-002","@screen-REC-01","@phase-1","@journey","@AUTH-001"],"steps":[{"pwStepLine":14,"gherkinStepLine":14,"keywordType":"Context","textWithKeyword":"Given a staff user with valid credentials","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":15,"keywordType":"Action","textWithKeyword":"When the user logs in through the login screen","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":16,"keywordType":"Action","textWithKeyword":"And the receptionist opens the patient registry","stepMatchArguments":[]},{"pwStepLine":17,"gherkinStepLine":17,"keywordType":"Action","textWithKeyword":"And the receptionist searches and then starts a new registration","stepMatchArguments":[]},{"pwStepLine":18,"gherkinStepLine":18,"keywordType":"Outcome","textWithKeyword":"Then potential matches are shown with minimum identifiers","stepMatchArguments":[]},{"pwStepLine":19,"gherkinStepLine":19,"keywordType":"Action","textWithKeyword":"When the receptionist confirms the possible match and saves","stepMatchArguments":[]},{"pwStepLine":20,"gherkinStepLine":20,"keywordType":"Outcome","textWithKeyword":"Then the patient timeline is visible","stepMatchArguments":[]}]},
  {"pwTestLine":23,"pickleLine":22,"tags":["@REC-001","@REC-002","@screen-REC-01","@phase-1"],"steps":[{"pwStepLine":24,"gherkinStepLine":23,"keywordType":"Context","textWithKeyword":"Given no duplicate match after search","stepMatchArguments":[]},{"pwStepLine":25,"gherkinStepLine":24,"keywordType":"Action","textWithKeyword":"When the receptionist completes registration","stepMatchArguments":[]},{"pwStepLine":26,"gherkinStepLine":25,"keywordType":"Outcome","textWithKeyword":"Then the generated MRN is displayed","stepMatchArguments":[]},{"pwStepLine":27,"gherkinStepLine":26,"keywordType":"Outcome","textWithKeyword":"And a patient card with MRN barcode can be printed","stepMatchArguments":[]}]},
]; // bdd-data-end