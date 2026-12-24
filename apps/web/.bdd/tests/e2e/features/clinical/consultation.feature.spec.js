// Generated from: e2e\features\clinical\consultation.feature
import { test } from "playwright-bdd";

test.describe('OPD consultation draft and finalize', () => {

  test('A doctor can open a consultation draft', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-OPD-01', '@security'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a real doctor user with valid credentials', null, { page }); 
    await When('the user opens the consultation screen for a valid visit', null, { page }); 
    await Then('the consultation draft form shows the visit context', null, { page }); 
    await And('the form is accessible', null, { page }); 
  });

  test('Finalize requires a created draft', { tag: ['@EHP-PHASE-001-2.1', '@phase-2', '@screen-OPD-01', '@security'] }, async ({ Given, When, Then, page }) => { 
    await Given('a real doctor user with valid credentials', null, { page }); 
    await When('the user opens the consultation screen without a draft', null, { page }); 
    await Then('the create action is disabled until a draft exists', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\clinical\\consultation.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-OPD-01","@security"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given a real doctor user with valid credentials","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the user opens the consultation screen for a valid visit","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then the consultation draft form shows the visit context","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And the form is accessible","stepMatchArguments":[]}]},
  {"pwTestLine":13,"pickleLine":13,"tags":["@EHP-PHASE-001-2.1","@phase-2","@screen-OPD-01","@security"],"steps":[{"pwStepLine":14,"gherkinStepLine":14,"keywordType":"Context","textWithKeyword":"Given a real doctor user with valid credentials","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":15,"keywordType":"Action","textWithKeyword":"When the user opens the consultation screen without a draft","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":16,"keywordType":"Outcome","textWithKeyword":"Then the create action is disabled until a draft exists","stepMatchArguments":[]}]},
]; // bdd-data-end